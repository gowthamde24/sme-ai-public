#!/usr/bin/env python3
"""What does the second ear of a call (app/telephony/language_ear.py) really do with a caller who speaks another language? (23 Dec 2026) OPT-IN, PAID: never run by the tests or CI.

    python scripts/call_language_check.py CLIPS_DIR --calls kn-01+kn-02,te-05+kn-05            # counts and prints the cost; sends nothing
    SARVAM_API_KEY=... python scripts/call_language_check.py CLIPS_DIR --calls kn-01+kn-02 --spend

CLIPS_DIR holds 16 kHz mono 16-bit WAV files named by the language spoken: te-01.wav, kn-01.wav ... Scripted or synthetic recordings ONLY, never a real caller's audio. Each call is its clips one after the other, one caller
turn each (without --calls: every clip is a call of one turn), played in real time through the call's own code: the recogniser locked to the line's language with the ear beside it, as telephone sound (300 to 3400 Hz, 8 kHz
A-law, as the phone company sends it; needs ffmpeg). Printed per turn: what the detector heard and how sure it was, how much later than the call's own recogniser it finished, how long the reply had to wait, and what the
rule decided. Counts and codes only, no words. The run stops before it costs more than --max-rupees. Results: docs/runbooks/call-language.md."""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
import time
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
from app.browser_voice.routes import OWNER_SILENCE_MS, stt_mode_for
from app.conversation.providers import SarvamRealtimeStt
from app.telephony import voicelink
from app.telephony.language_ear import (
    DETECTOR_SILENCE_MS,
    EAR_MODEL,
    PRODUCT_LANGUAGES,
    LanguageEar,
)
from app.telephony.pcm import Resampler

RUPEES_PER_MINUTE = 0.50   # Sarvam's list price for speech to text, pay as you go
RATE, FRAME, QUIET_S = 16000, 640, 2.0


class Spent:
    seconds = 0.0


def read(path: Path) -> bytes:
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise SystemExit(f"{path.name}: must be 16 kHz mono 16-bit")
        return w.readframes(w.getnframes())


def telephone(pcm: bytes) -> bytes:
    """What the call's code gets from the phone company, turned into what it hands to the recogniser."""
    command = ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af", "highpass=f=300,lowpass=f=3400", "-ar", "8000", "-f", "alaw", "-"]
    return Resampler(8000, RATE).process(voicelink.alaw_to_pcm(subprocess.run(command, input=pcm, capture_output=True, check=True).stdout))


async def played(pcm: bytes) -> AsyncIterator[bytes]:
    began = time.monotonic()
    pcm += b"\0" * int(QUIET_S * RATE) * 2
    for i, at in enumerate(range(0, len(pcm), FRAME)):
        await asyncio.sleep(max(0.0, began + i * FRAME / 2 / RATE - time.monotonic()))
        Spent.seconds += FRAME / 2 / RATE
        yield pcm[at : at + FRAME]


async def until_done(turn: Any) -> float:
    if turn.open:
        await asyncio.wait(set(turn.open))
    return time.monotonic()


async def call(key: str, line: str, turns: list[tuple[str, bytes]]) -> None:
    ear = LanguageEar(lambda: SarvamRealtimeStt(key, language="auto", model=EAR_MODEL, silence_ms=DETECTOR_SILENCE_MS, end=True), PRODUCT_LANGUAGES, line, turns=len(turns), decides=True)
    ear.usage = Usage()
    for name, pcm in turns:
        locked = ear.over(SarvamRealtimeStt(key, language=line, silence_ms=OWNER_SILENCE_MS, mode=stt_mode_for(line)))
        words, turn = "", ear._now
        async for ev in locked.events(played(pcm)):
            if ev.kind == "final":
                words = ev.text
                break
        ended = time.monotonic()
        done = asyncio.ensure_future(until_done(turn))
        verdict = await ear.verdict(line, words)
        waited = time.monotonic() - ended
        await asyncio.sleep(1.5)   # (the reply is being spoken)
        heard = turn.heard
        print({"turn": name, "heard": heard and heard.language, "confidence": heard and heard.confidence, "sure": heard is not None and heard.sure, 
               "later_ms": round((await done - ended) * 1000), "reply_waited_ms": round(waited * 1000), "switch_to": verdict.switch_to, "why": verdict.why, "own_letters_for_the_reply": verdict.text is not None}, flush=True)
        if verdict.switch_to:
            break
    print({"counts": ear.counts})
    await ear.close()


class Usage:
    """The ear counts the seconds it sent here, as in a call."""

    @property
    def stt_seconds(self) -> float:
        return Spent.seconds

    @stt_seconds.setter
    def stt_seconds(self, value: float) -> None:
        Spent.seconds = value


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips", type=Path)
    ap.add_argument("--calls", default="", help="calls with commas, turns with +: kn-01+kn-02,te-05+kn-05")
    ap.add_argument("--line", default="te", help="the line's language (the call's own recogniser)")
    ap.add_argument("--max-rupees", type=float, default=5.0)
    ap.add_argument("--spend", action="store_true", help="really send the audio (paid)")
    args = ap.parse_args()

    def clip(name: str) -> tuple[str, bytes]:
        found = sorted(args.clips.glob(f"{name}*.wav"))
        if not found:
            raise SystemExit(f"no clip {name}")
        return name, telephone(read(found[0]))

    names = [c.split("+") for c in args.calls.split(",")] if args.calls else [[p.stem] for p in sorted(args.clips.glob("*.wav"))]
    calls = [[clip(n) for n in one] for one in names]

    def most(turns: list[tuple[str, bytes]]) -> float:   # rupees: the call's own recogniser with the quiet after each clip
        lengths = [len(pcm) / 2 / RATE for _, pcm in turns]
        return sum(2 * s + 2 * QUIET_S for s in lengths) / 60 * RUPEES_PER_MINUTE

    print(f"{len(calls)} calls, at most Rs {sum(map(most, calls)):.2f}")
    if not args.spend:
        print("nothing was sent (add --spend)")
        return 0
    key = os.environ.get("SARVAM_API_KEY", "")
    if not key:
        raise SystemExit("SARVAM_API_KEY is not set")
    for turns in calls:
        if Spent.seconds / 60 * RUPEES_PER_MINUTE + most(turns) > args.max_rupees:
            raise SystemExit("stopped: the next call could go over --max-rupees")
        await call(key, args.line, turns)
    print(f"sent {Spent.seconds:.0f} s, about Rs {Spent.seconds / 60 * RUPEES_PER_MINUTE:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
