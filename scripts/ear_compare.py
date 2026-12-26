#!/usr/bin/env python3
"""Does the recogniser of a call hear the words of a business? Four requests on the same telephone sound: today's (saaras:v3-realtime), the same with the business's words (`prompt`), saaras:v4, and saaras:v4 with the words
(`keyterms`). OPT-IN and PAID; never run by CI.

  python scripts/ear_compare.py make FOLDER --spend    speaks scripts/ear_compare_cases.json with several voices (Sarvam, or --engine cartesia), makes telephone sound of it (300-3400 Hz, 8 kHz A-law, light and strong noise, short
                                                       losses) and writes FOLDER/*.wav and FOLDER/cases.json. The clean voices are kept in FOLDER/clean: a second run pays for nothing twice.
  python scripts/ear_compare.py run FOLDER --spend     plays each file at the speed of a call to the four requests and prints, per file and in total: were the key words heard, what was written instead, the delay from the end of the
                                                       speech to the final text, and the words of the list that were written although nobody said them ("near": sentences with a word that sounds like one of the list).
      --ear       also the second listener of a call (language "auto"), without and with the words: is the language still found?
      --only te-01,te-05    only these sentences     --arms v3,v3+words    only these requests     --json FILE    everything also as JSON

Without --spend both only count and print the cost. Keys: SARVAM_API_KEY (CARTESIA_API_KEY for --engine cartesia), from the environment only; never printed.

Own recordings: put 8 kHz mono 16-bit WAV files in a folder with a cases.json beside them:
  {"businesses": {"shop": {"name": "...", "assistant": "...", "pack": {...as the fact pack...}}  or  {"words": ["గ్రీన్", "సారీస్"]}},
   "files": [{"file": "call1.wav", "language": "te", "business": "shop", "text": "what was really said", "keys": ["green", "saree", "సురేష్/suresh"], "speech_end_s": 2.4}]}
A key is a word of app/telephony/word_hints.py (every way to write it counts) or the accepted spellings with "/". "never": ["black"] are words that count as a miss when they are written (heard on a real call though nobody said them). `speech_end_s` may be left out (then: the last loud sound). A caller's recording is personal data: only with their consent."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import array
import asyncio
import io
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
import wave
import zlib
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from itertools import zip_longest
from pathlib import Path
from statistics import median
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))

from app.browser_voice.routes import stt_mode_for  # noqa: E402
from app.conversation.endpointing import endpoint_ms, rms  # noqa: E402
from app.conversation.providers import V3, V4, CartesiaStreamTts, Fell, SarvamRealtimeStt  # noqa: E402
from app.conversation.voices import default_config  # noqa: E402
from app.telephony import word_hints  # noqa: E402
from app.telephony.language_ear import DECIDE_S, DETECTOR_SILENCE_MS, EAR_MODEL  # noqa: E402
from app.telephony.pcm import Resampler  # noqa: E402
from app.telephony.voicelink import alaw_to_pcm, pcm_to_alaw  # noqa: E402
from app.voice.interface import VoiceError  # noqa: E402
from app.voice.sarvam import SarvamTts  # noqa: E402

LINE_RATE, STT_RATE = 8000, 16000
FRAME = STT_RATE // 50 * 2          # 20 ms, as a call sends it
STT_RUPEES_A_MINUTE = 0.49          # docs.sarvam.ai/api/getting-started/pricing, pay as you go, read 26 Dec 2026
TTS_RUPEES_A_CHARACTER = 0.002      # Bulbul v4 Flash, the same page
CASES = Path(__file__).with_name("ear_compare_cases.json")
LEAD_S, TAIL_S = 0.3, 1.6
CONDITIONS = {"clean": (None, 0.0), "light": (22.0, 0.005), "strong": (8.0, 0.04)}   # (speech over noise in dB, the share of 20 ms pieces where a loss begins)
ARMS = {"v3": V3, "v3+words": V3, "v4": V4, "v4+words": V4}
EAR_ARMS = ("ear", "ear+words")
# other right ways to write a word of the table (the ear is judged, not the spelling)
ALSO = {
    "green": ("గ్రీను", "हरे", "हरी"), "blue": ("नीले", "नीली"), "black": ("काले", "काली"), "saree": ("సారీ", "శారీ", "చీర", "साड़ि", "साडी", "ಸಾರಿ", "ಸಾರೀ", "ಸ್ಯಾರಿ", "ಸೀರೆ", "sari"), "eleven": ("11", "లెవెన్", "ఎలెవన్", "లెవన్", "इलेवेन", "ಎಲೆವೆನ್", "ಲೆವೆನ್"), "three": ("3",),
    "colour": ("color", "రంగు", "कलर"), "blouse": ("బ్లౌస్", "ब्लाउस", "ಬ್ಲೌಸ್"), "flat": ("ఫ్లాట్", "ఫ్లాట", "ಫ್ಲ್ಯಾಟ್", "ಫ್ಲಾಟ್", "फ्लैट"), "plot": ("ప్లాట్", "ప్లాట", "प्लाट", "ಪ್ಲಾಟ್"), "block": ("బ్లాక్స్", "ब्लॉक", "ಬ್ಲಾಕ್"),
    "biryani": ("బిరియానీ", "బిర్యాని", "बिरियानी", "ಬಿರ್ಯಾನಿ", "biriyani"), "math": ("మాథ్స్", "ಮ್ಯಾತ್ಸ್", "maths"), "tile": ("టైల్", "टाइल", "ಟೈಲ್"), "oil": ("आयल",), "granite": ("ಗ್ರ್ಯಾನೈಟ್",), "banarasi": ("banarsi",),
    "monday": ("మండె", "मन्डे", "ಮಂಡೆ"), "sunday": ("సండె", "सन्डे", "ಸಂಡೆ"), "appointment": ("अपॉइन्टमेंट", "अपॉइंटमेन्ट"), "x-ray": ("xray",), "kanchi": ("కాంచీ",),
}


# ---- judging the words (tests/test_ear_compare.py) -----------------------------------------------------------------------------------------------


def plain(text: str) -> str:
    """Small letters, no joiners, no punctuation, one space between words."""
    text = unicodedata.normalize("NFC", text).casefold().replace("\u200c", "").replace("\u200d", "")
    return " ".join("".join(c if c.isalnum() or unicodedata.category(c) in ("Mn", "Mc") else " " for c in text).split())


def spellings(key: str) -> list[str]:
    out: list[str] = []
    for one in key.split("/"):
        known = word_hints.known(one)
        out += [one, known, *ALSO.get(known, ()), *(form for cell in word_hints.WORDS.get(known, ()) for form in cell)]
    return list(dict.fromkeys(p for w in out if (p := plain(w))))


def heard(key: str, text: str, *, whole: bool = False) -> bool:
    """Is the word in the text, in any of its spellings, at the start of a word (an ending may follow: సారీస్‌లో)? `whole`: only as a word of its own."""
    said = plain(text)
    return any(re.search(r"(?:^| )" + " ?".join(map(re.escape, form.split())) + ("(?: |$)" if whole else ""), said) for form in spellings(key))


def made_up(words: tuple[str, ...], text: str, spoken: str) -> list[str]:
    """The words of the list that were written although nobody said them. (For every request the same list, also for one that did not send it: that is how often it happens anyway.)"""
    return sorted({word_hints.known(w) for w in words if heard(w, text, whole=True) and not heard(w, spoken)})


def words_for(business: dict[str, Any], language: str) -> tuple[str, ...]:
    own = business.get("words")
    if isinstance(own, dict):
        own = own.get(language, [])
    if isinstance(own, list):
        return tuple(str(w) for w in own)
    return word_hints.words(business.get("pack"), language, business=str(business.get("name") or ""), assistant=str(business.get("assistant") or ""))


# ---- making the sound ----------------------------------------------------------------------------------------------------------------------------


def read_wav(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path)) as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit(f"{path.name}: must be mono 16-bit (ffmpeg -i in.wav -ac 1 -ar 8000 -c:a pcm_s16le out.wav)")
        return w.readframes(w.getnframes()), w.getframerate()


def write_wav(path: Path, pcm: bytes, rate: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


def _filtered(samples: list[float], rate: int, cut: float, *, high: bool) -> list[float]:
    """One second-order Butterworth filter."""
    w = 2 * math.pi * cut / rate
    alpha, cos = math.sin(w) / math.sqrt(2), math.cos(w)
    b1 = -(1 + cos) if high else 1 - cos
    b0 = abs(b1) / 2
    a0, a1, a2 = 1 + alpha, -2 * cos, 1 - alpha
    x1 = x2 = y1 = y2 = 0.0
    out = []
    for x in samples:
        y = (b0 * x + b1 * x1 + b0 * x2 - a1 * y1 - a2 * y2) / a0
        x1, x2, y1, y2 = x, x1, y, y1
        out.append(y)
    return out


def _pcm(samples: list[float]) -> bytes:
    return array.array("h", (max(-32768, min(32767, round(s))) for s in samples)).tobytes()


def telephone(pcm: bytes, rate: int, condition: str, seed: str) -> tuple[bytes, float]:
    """(8 kHz telephone sound with noise and losses, where the speech ends in seconds). The same seed gives the same sound."""
    over_noise, loss = CONDITIONS[condition]
    dice = random.Random(zlib.crc32(f"{seed}/{condition}".encode()))   # noqa: S311 - noise, not a secret
    samples = [float(s) for s in array.array("h", pcm[: len(pcm) // 2 * 2])]
    for _ in range(2):
        samples = _filtered(_filtered(samples, rate, 300.0, high=True), rate, 3400.0, high=False)
    narrow = array.array("h", Resampler(rate, LINE_RATE).process(_pcm(samples)))
    speech = [0.0] * int(LEAD_S * LINE_RATE) + [float(s) for s in narrow]
    end_s = speech_end(_pcm(speech), LINE_RATE)
    speech += [0.0] * int(TAIL_S * LINE_RATE)
    if over_noise is not None:
        loud = [s * s for s in speech if abs(s) > 200]
        level = math.sqrt(sum(loud) / max(1, len(loud))) / 10 ** (over_noise / 20)
        slow, noise = 0.0, []
        for _ in speech:   # street and fan: more low than high
            white = dice.gauss(0.0, 1.0)
            slow = 0.85 * slow + white
            noise.append(slow + 0.3 * white)
        noise = _filtered(noise, LINE_RATE, 300.0, high=True)
        scale = level / math.sqrt(sum(n * n for n in noise) / len(noise))
        speech = [s + n * scale for s, n in zip(speech, noise, strict=True)]
    piece, at = LINE_RATE // 50, 0
    while at < len(speech):
        gone = dice.randint(1, 3) * piece if dice.random() < loss else 0
        speech[at : at + gone] = [0.0] * len(speech[at : at + gone])
        at += gone or piece
    return alaw_to_pcm(pcm_to_alaw(_pcm(speech))), end_s


def speech_end(pcm: bytes, rate: int) -> float:
    step = rate // 50 * 2
    loud = [rms(pcm[i : i + step]) for i in range(0, len(pcm), step)]
    most = max(loud, default=0.0)
    return (max((i for i, level in enumerate(loud) if level > 0.1 * most), default=-1) + 1) * 0.02


def voices(language: str, engine: str, how_many: int) -> list[tuple[str, str, str]]:
    """(name for the file, model, voice): women and men in turns, no children's, story or news voices."""
    kinds: list[list[tuple[str, str, str]]] = []
    for gender in ("female", "male"):
        found: dict[str, tuple[str, str, str]] = {}
        for v in default_config().voices_of(language, gender, listed_only=True):
            one = v.voices.primary
            if one.engine.startswith(engine) and not re.search("kids|stories|character|news|sports|documentary", one.voice):
                found.setdefault(v.name, (v.name.lower(), one.model, one.voice))
        kinds.append(list(found.values()))
    return [v for pair in zip_longest(*kinds) for v in pair if v is not None][:how_many]


async def speak(engine: str, key: str, text: str, language: str, model: str, voice: str) -> tuple[bytes, int]:
    if engine == "cartesia":
        tts = CartesiaStreamTts(key, voice_id=voice, model=model)
        return b"".join([chunk async for chunk in tts.stream(text, language)]), tts.sample_rate
    speech = await asyncio.to_thread(SarvamTts(key, model).synthesize, text, language, speaker=voice)
    with wave.open(io.BytesIO(speech.audio)) as w:
        return w.readframes(w.getnframes()), w.getframerate()


async def make(args: argparse.Namespace) -> int:
    cases = json.loads((args.cases or CASES).read_text(encoding="utf-8"))
    conditions = args.conditions.split(",")
    if unknown := set(conditions) - set(CONDITIONS):
        raise SystemExit(f"unknown condition {sorted(unknown)}: {', '.join(CONDITIONS)}")
    clean = [(s, name, model, voice, args.folder / "clean" / f"{s['id']}-{args.engine}-{name}.wav")
             for s in chosen(cases["sentences"], args.only) for name, model, voice in voices(s["language"], args.engine, args.voices * (2 if s.get("priority") else 1))]
    todo = [c for c in clean if not c[4].exists()]
    characters = sum(len(c[0]["text"]) for c in todo)
    cost = f"about Rs {characters * TTS_RUPEES_A_CHARACTER:.0f}" if args.engine == "sarvam" else "Cartesia credits: look up the plan's price"
    print(f"{len(clean)} spoken sentences, {len(todo)} still to make: {characters} characters ({cost}); {len(clean) * len(conditions)} files")
    if not args.spend:
        print("nothing was sent; add --spend")
        return 0
    key = key_of("CARTESIA_API_KEY" if args.engine == "cartesia" else "SARVAM_API_KEY") if todo else ""
    (args.folder / "clean").mkdir(parents=True, exist_ok=True)
    for n, (s, _, model, voice, path) in enumerate(todo, 1):
        for attempt in (1, 2, 3):
            try:
                pcm, rate = await speak(args.engine, key, s["text"], s["language"], model, voice)
                break
            except VoiceError as err:
                if attempt == 3:
                    raise SystemExit(f"the voice failed at {path.name} ({err.code}); run it again, what was made is kept") from None
                await asyncio.sleep(5 * attempt)
        write_wav(path, pcm, rate)
        print(f"\r{n}/{len(todo)}", end="", flush=True)
        await asyncio.sleep(0.3)
    files = []
    for s, name, _, _, path in clean:
        pcm, rate = read_wav(path)
        for condition in conditions:
            sound, end_s = telephone(pcm, rate, condition, path.stem)
            to = f"{path.stem}-{condition}.wav"
            write_wav(args.folder / to, sound, LINE_RATE)
            files.append({"file": to, "voice": name, "condition": condition, "speech_end_s": round(end_s, 2), **{k: s[k] for k in ("id", "language", "business", "text", "keys", "without", "near", "never") if k in s}})
    (args.folder / "cases.json").write_text(json.dumps({"businesses": cases["businesses"], "files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(files)} files and cases.json in {args.folder}")
    return 0


# ---- listening -----------------------------------------------------------------------------------------------------------------------------------


@dataclass
class Result:
    file: str
    arm: str
    condition: str
    without: bool
    near: bool
    text: str = ""
    keys: int = 0
    missed: list[str] = field(default_factory=list)
    made_up: list[str] = field(default_factory=list)
    delay_ms: int | None = None
    language: str | None = None
    right_language: bool | None = None
    failed: str = ""   # why it says nothing about this request: refused, broken, the spare had to take over, no final text


class Line:
    """The file as a phone line gives it: a piece is there when its time has come, whoever is listening, and what was not taken yet comes at once."""

    def __init__(self, pcm: bytes, lead_s: float = 0.0) -> None:
        self.pcm = pcm + bytes(int(4.0 * STT_RATE) * 2)   # quiet after the file's own end
        self.at = 0
        self.began = time.monotonic() + lead_s

    @property
    def now(self) -> float:
        return time.monotonic() - self.began

    async def frames(self) -> AsyncIterator[bytes]:
        while self.at < len(self.pcm):
            await asyncio.sleep(max(0.0, (self.at + FRAME) / 2 / STT_RATE - self.now))
            frame = self.pcm[self.at : self.at + FRAME]
            self.at += len(frame)
            yield frame

    async def for_the_ear(self, end_s: float) -> AsyncIterator[bytes]:
        """As app/telephony/language_ear.py gives it to the second listener: the caller's turn, then quiet as fast as the line takes it until it can decide."""
        async for frame in self.frames():
            yield frame
            if self.at / 2 / STT_RATE >= end_s + 0.35:
                break
        for _ in range(int(max(0.5, DECIDE_S - self.at / 2 / STT_RATE) * 10)):
            yield bytes(STT_RATE // 10 * 2)


class Door:
    """The service refuses connections opened in a burst: a little time between two."""

    def __init__(self, gap_s: float = 0.4) -> None:
        self.gap_s, self._next = gap_s, 0.0

    async def through(self) -> None:
        now = time.monotonic()
        mine = self._next = max(now, self._next + self.gap_s)
        await asyncio.sleep(mine - now)


async def listen(key: str, door: Door, case: dict[str, Any], arm: str, pcm: bytes, end_s: float, words: tuple[str, ...], ear_words: tuple[str, ...], pause_ms: int | None = None) -> Result:
    """One file through one request: the very class a call uses, with its spare, so what is measured is what a call would get."""
    language = case["language"]
    out = Result(case["file"], arm, str(case.get("condition") or "-"), bool(case.get("without")), bool(case.get("near")), keys=len(case["keys"]) + len(case.get("never", ())))
    ear, fell = arm in EAR_ARMS, Fell()
    hints = (ear_words if ear else words) if arm.endswith("+words") else ()
    parts: list[str] = []
    await door.through()
    line = Line(pcm, 0.0 if ear else 0.5)   # (as in a call, the connection is opened before the caller speaks)

    async def turns() -> None:
        while True:
            if ear:
                stt = SarvamRealtimeStt(key, language="auto", model=EAR_MODEL, silence_ms=DETECTOR_SILENCE_MS, end=True, hints=hints, spare=EAR_MODEL, fell=fell)
            else:
                stt = SarvamRealtimeStt(key, language=language, model=ARMS[arm], silence_ms=pause_ms or endpoint_ms(language), mode=stt_mode_for(language), hints=hints, spare=V3, fell=fell)
            final = False
            async for ev in stt.events(line.for_the_ear(end_s) if ear else line.frames()):
                if ev.kind == "final":
                    final = True
                    parts.append(ev.text)
                    out.delay_ms, out.language = round((line.now - end_s) * 1000), ev.language
            if ear or not final or line.now >= end_s - 0.1:   # (they paused in the middle: the rest is another turn, as in a call)
                return

    try:
        await asyncio.wait_for(turns(), len(pcm) / 2 / STT_RATE + 12)
    except TimeoutError:
        out.failed = "" if parts else "no_final"
    except VoiceError as err:
        out.failed = err.code
    if fell.yes:
        out.failed = "spare_took_over"
    elif not parts and not out.failed:
        out.failed = "no_final"
    out.text = " ".join(p for p in parts if p).strip()
    out.missed = [k for k in case["keys"] if not heard(k, out.text)] + [f"{k} (never said)" for k in case.get("never", ()) if heard(k, out.text)]
    out.made_up = made_up(ear_words if ear else words, out.text, case["text"])
    out.right_language = out.language == language if ear else None
    return out


def table(results: list[Result], arms: list[str]) -> list[str]:
    """The totals, one line for each request and kind of sound."""
    lines = [f"{'request':<10} {'sound':<8} {'files':>5} {'failed':>6} {'key words heard':>18} {'all heard':>10} {'made up*':>9} {'near**':>8} {'without***':>10} {'delay ms (half / 9 of 10)':>26}"]
    for condition in [*dict.fromkeys(r.condition for r in results), "all"]:
        for arm in arms:
            every = [r for r in results if r.arm == arm and condition in ("all", r.condition)]
            ok = [r for r in every if not r.failed]
            keys, missed = sum(r.keys for r in ok), sum(len(r.missed) for r in ok)
            delays = sorted(r.delay_ms for r in ok if r.delay_ms is not None)
            near, without = ([r for r in ok if getattr(r, kind)] for kind in ("near", "without"))
            lines.append(f"{arm:<10} {condition:<8} {len(every):>5} {len(every) - len(ok):>6} {f'{keys - missed}/{keys} {100 * (keys - missed) / max(1, keys):.0f}%':>18} {f'{sum(not r.missed for r in ok)}/{len(ok)}':>10} "
                         f"{sum(len(r.made_up) for r in ok):>9} {f'{sum(bool(r.made_up) for r in near)}/{len(near)}':>8} {f'{sum(bool(r.made_up) for r in without)}/{len(without)}':>10} {f'{round(median(delays))} / {delays[int(len(delays) * 0.9)]}' if delays else '-':>26}"
                         + (f"   language right {sum(bool(r.right_language) for r in ok)}, wrong {sum(r.language is not None and not r.right_language for r in ok)}, none {sum(r.language is None for r in ok)}" if arm in EAR_ARMS else ""))
    return [*lines, "*   words of the business's list that were written although nobody said them (the requests without the list: how often that happens anyway)",
            "**  in how many of the sentences with a word that sounds like one of the list (blue, beans, green tea)", "*** in how many of the sentences that hold no word of the list"]


def chosen(rows: list[dict[str, Any]], only: str) -> list[dict[str, Any]]:
    wanted = {w.strip() for w in only.split(",") if w.strip()}
    return [r for r in rows if not wanted or str(r.get("id")) in wanted]


def key_of(name: str) -> str:
    key = os.environ.get(name, "").strip()
    if not key:
        raise SystemExit(f"{name} is not set in the environment")
    return key


async def run(args: argparse.Namespace) -> int:
    doc = json.loads((args.cases or args.folder / "cases.json").read_text(encoding="utf-8"))
    cases = chosen(doc["files"], args.only)
    arms = args.arms.split(",")
    if unknown := set(arms) - set(ARMS):
        raise SystemExit(f"unknown request {sorted(unknown)}: {', '.join(ARMS)}")
    sounds: dict[str, tuple[bytes, float]] = {}
    for case in cases:
        pcm, rate = read_wav(args.folder / case["file"])
        if rate != LINE_RATE:
            raise SystemExit(f"{case['file']}: must be 8 kHz (ffmpeg -i in.wav -ac 1 -ar 8000 -c:a pcm_s16le out.wav)")
        sounds[case["file"]] = Resampler(LINE_RATE, STT_RATE).process(pcm), float(case.get("speech_end_s") or speech_end(pcm, rate))
    seconds = sum((end_s + 1.0) * len(arms) + (max(end_s + 1.0, DECIDE_S + 0.5) * 2 if args.ear else 0) for _, end_s in sounds.values())
    arms += EAR_ARMS if args.ear else ()
    rupees = seconds / 60 * STT_RUPEES_A_MINUTE
    print(f"{len(cases)} files, {len(cases) * len(arms)} listenings, about {seconds / 60:.0f} minutes of sound: about Rs {rupees:.0f}, about {(seconds + len(cases) * len(arms)) / args.at_once / 60:.0f} minutes")
    if not args.spend:
        print("nothing was sent; add --spend")
        return 0
    if rupees > args.max_rupees:
        raise SystemExit(f"more than --max-rupees {args.max_rupees:.0f}")
    key, room, door = key_of("SARVAM_API_KEY"), asyncio.Semaphore(args.at_once), Door()
    results: list[Result] = []
    dropped = {word_hints.known(w.strip()) for w in args.drop.split(",") if w.strip()}

    async def one(case: dict[str, Any]) -> None:
        business = doc["businesses"].get(case.get("business")) or {}
        words, ear_words = (tuple(w for w in words_for(business, language) if word_hints.known(w) not in dropped) for language in (case["language"], "en"))
        async with room:
            got = [await listen(key, door, case, arm, *sounds[case["file"]], words, ear_words, args.pause_ms) for arm in arms]
        results.extend(got)
        print(f"\n{case['file']}   said: {case['text']}")
        for r in got:
            verdict = f"FAILED {r.failed}" if r.failed else "all key words" if not r.missed else "MISSED " + ", ".join(r.missed)
            print(f"  {r.arm:<10} {verdict:<34} {'-' if r.delay_ms is None else r.delay_ms:>5} ms  wrote: {r.text}" + (f"   MADE UP {', '.join(r.made_up)}" if r.made_up else "") + (f"   language {r.language or 'none'}" if r.arm in EAR_ARMS else ""), flush=True)

    await asyncio.gather(*(one(c) for c in cases))
    print("\n" + "\n".join(table(results, arms)))
    if args.json:
        args.json.write_text(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    for name, does in (("make", make), ("run", run)):
        p = sub.add_parser(name)
        p.set_defaults(does=does)
        p.add_argument("folder", type=Path)
        p.add_argument("--cases", type=Path, help="another JSON than the usual one")
        p.add_argument("--only", default="", help="sentence ids with commas")
        p.add_argument("--spend", action="store_true", help="really send (paid)")
        if name == "make":
            p.add_argument("--engine", choices=("sarvam", "cartesia"), default="sarvam")
            p.add_argument("--voices", type=int, default=2, help="voices for each sentence (the misheard and the near ones get twice as many, where the language has them)")
            p.add_argument("--conditions", default="light,strong", help=", ".join(CONDITIONS))
        else:
            p.add_argument("--arms", default=",".join(ARMS))
            p.add_argument("--ear", action="store_true")
            p.add_argument("--drop", default="", help="leave these words (every way to write them) out of the list that is sent, with commas: does one of them do harm?")
            p.add_argument("--pause-ms", type=int, help="the quiet that ends a turn (default: a call's own for the language, 300 to 380)")
            p.add_argument("--at-once", type=int, default=2)
            p.add_argument("--max-rupees", type=float, default=60.0)
            p.add_argument("--json", type=Path)
    args = ap.parse_args(argv)
    return int(asyncio.run(args.does(args)))


if __name__ == "__main__":
    raise SystemExit(main())
