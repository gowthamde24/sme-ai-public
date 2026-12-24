#!/usr/bin/env python3
"""Load test of the phone: N calls at once on the VoiceLink stream route, with pretend callers. No phone network, no provider.

  cd services/ai-api
  .venv/bin/python ../../scripts/voicelink_load.py --base-url wss://<staging api> --calls 5 --seconds 60

Each call opens the same WebSocket VoiceLink opens and sends the same messages (`SimulatedVoicelink`, app/telephony/simulator.py): connected, start, A-law 8 kHz audio in 20 ms frames, stop. The caller speaks (a tone, or
--audio FILE: raw A-law 8 kHz) for 2 s, is quiet for 6 s, and again, until --seconds have passed.

THE TOKEN AND THE NUMBERS come from the environment only and are never printed:
  VOICELINK_LOAD_TOKEN   the staging bot's address token (the value of staging's VOICELINK_WS_TOKEN)
  VOICELINK_LOAD_FROM    the caller: one number of staging's TELEPHONY_SANDBOX_NUMBERS
  VOICELINK_LOAD_TO      the line that is called: a VoiceLink line of a staging TEST workspace, with incoming calls on

SETTINGS STAGING NEEDS FIRST (an approved deploy; put them back afterwards). WITHOUT THE FIRST ONE THIS TEST SPENDS MONEY: the calls would then use the real speech and model providers.
  TELEPHONY_FAKE_PROVIDERS=true    a pretend recogniser, voice and model answer; nothing is asked of Sarvam, Cartesia or Anthropic; no call is placed; no credits are charged. It needs TELEPHONY_MODE=sandbox.
                                   (SPEECH_PROVIDER=fake and LLM_PROVIDER=fake do NOT do this: phone calls do not read them.)
  TELEPHONY_MODE=sandbox           as staging has it: only the sandbox numbers are answered
  TELEPHONY_MAX_CONCURRENT=<n>     at least --calls to hold them all; lower to see refusals
  EXTRA_LINES                      when it is on, the test workspace also needs that many lines of its own, else its calls are refused
The voice keys and BROWSER_VOICE_ENABLED must stay as they are: without them the route answers nothing. While the switch is on every call to staging gets the pretend assistant.
This script cannot see the server's settings. It refuses to start until you say you checked them: --providers-are-fake.

IT WRITES to the staging database: one call row (marked sandbox) for each answered call and, only with REFUSED_CALLS_RECORD=true, one missed call for each refused one, and the staff get the "phone lines full" e-mail when calls are refused.

IT NEVER RUNS AGAINST PRODUCTION: only this machine and staging's own API addresses are accepted, a tagged staging revision (<tag>---...) among them (a list, so any other address is refused: app.stack19.com, api.stack19.com, every address of stack19-production).

REPORT: calls connected / answered / refused, time to the first audio (from the start message), gaps (more than --gap-ms between two pieces of audio while the assistant is speaking; it sends 100 ms pieces, ahead of time),
bad frames, our own frames sent late (this machine or the network was too slow: then the other numbers mean less), errors. A `refused` call is one the server closed within 5 s without any audio.
Each gap is printed with its call (1 is the first that began), when it began and ended (ms from that call's start message) and whether the caller was silent in it (then it lies inside an answer; else look at the turn's end first).
Exit code 0 only when every call was answered and there was no error and no gap. --json prints the same as one JSON object."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import time
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
from websockets.asyncio import client as ws_client  # noqa: E402
from websockets.exceptions import ConnectionClosed, InvalidStatus  # noqa: E402

from app.telephony import voicelink  # noqa: E402
from app.telephony.simulator import SimulatedVoicelink, tone  # noqa: E402

LOCAL = frozenset({"localhost", "127.0.0.1", "::1"})
STAGING = frozenset({"sme-api-620338396268.asia-south1.run.app", "sme-api-xdnvxjiara-el.a.run.app", "api.staging.stack19.com"})   # staging's API and nothing else
# a tagged revision of the same staging service (one that gets no traffic): <tag>---<staging's own address>; the tag has no "---" of its own
STAGING_TAG = re.compile(r"(?!.*---.*---)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?---sme-api-xdnvxjiara-el\.a\.run\.app")
FRAME_MS = 20
LATE_S = 0.1            # a frame of ours sent this much after its moment is late
FADE_S = 0.1            # audio that comes this soon after a clear is the fade-out of the reply that was cut
REFUSED_WITHIN_S = 5.0
SPEAK_MS, QUIET_MS = 2000, 6000


def target(base_url: str) -> str:
    """The stream address without its token, or ValueError. A list of what is allowed, never of what is forbidden: an unknown address of production is refused too."""
    parts = urlsplit(base_url.strip())
    try:
        port = parts.port
    except ValueError:
        raise ValueError("the base URL has no valid port") from None
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https", "ws", "wss") or not host or parts.username is not None or parts.password is not None or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("give the bare address of the API, for example wss://host")
    staging = host in STAGING or STAGING_TAG.fullmatch(host) is not None
    if host not in LOCAL and not staging:
        raise ValueError("REFUSED: this test runs only against this machine or the staging API, never against production")
    secure = parts.scheme in ("https", "wss")
    if staging and (not secure or port not in (None, 443)):
        raise ValueError("REFUSED: staging is reached over wss:// on its own port only")
    shown = f"[{host}]" if ":" in host else host
    return f"{'wss' if secure else 'ws'}://{shown}{f':{port}' if port else ''}/v1/telephony/voicelink/ws/"


class SocketWire:
    """The simulator's wire over a real WebSocket."""

    def __init__(self, ws: Any) -> None:
        self._ws = ws
        self.closed_at: float | None = None
        self._closing: asyncio.Task[None] | None = None

    async def send_text(self, data: str) -> None:
        await self._ws.send(data)

    async def receive_text(self) -> str | None:
        try:
            raw = await self._ws.recv()
        except ConnectionClosed:
            self.closed_at = time.monotonic()
            return None
        return raw if isinstance(raw, str) else raw.decode("utf-8", "replace")

    def close(self) -> None:
        if self._closing is None:
            self._closing = asyncio.ensure_future(self._ws.close())

    async def wait_closed(self) -> None:
        self.close()
        if self._closing is not None:
            await self._closing


class PacedCaller(SimulatedVoicelink):
    """The simulated VoiceLink, with each frame sent at its own moment of the clock (a sleep after every frame would drift slower than a real call), and what was sent late counted."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.late = 0
        self.sent = 0
        self._next_at: float | None = None

    async def say(self, pcm: bytes, *, frame_ms: int = FRAME_MS) -> None:
        paced, self.pace = self.pace, 0
        size = self.rate * 2 * frame_ms // 1000
        try:
            for i in range(0, len(pcm), size):
                now = time.monotonic()
                at = self._next_at if self._next_at is not None else now
                if at > now:
                    await asyncio.sleep(at - now)
                elif now - at > LATE_S:
                    self.late += 1
                await super().say(pcm[i : i + size], frame_ms=frame_ms)
                self.sent += 1
                self._next_at = at + frame_ms / 1000
        finally:
            self.pace = paced


@dataclass(frozen=True)
class Gap:
    call: int
    from_ms: int            # everything received had been played
    to_ms: int              # the next piece came
    ms: int
    inside_answer: bool     # the caller did not speak in it


@dataclass
class CallResult:
    connected: bool = False
    answered: bool = False
    refused: bool = False
    first_audio_ms: int | None = None
    gaps: int = 0
    longest_gap_ms: int = 0
    pieces: int = 0
    frames_sent: int = 0
    frames_late: int = 0
    bad_frames: int = 0
    ended_early: bool = False
    error: str = ""
    holes: list[Gap] = field(default_factory=list)


def holes_of(media: list[tuple[float, bytes]], marks: list[tuple[float, str]], clears: list[float], gap_ms: int, *, talked: Sequence[float] = (), call: int = 1) -> list[Gap]:
    """A gap is a wait between two pieces of audio that is longer than `gap_ms` AFTER everything already received has been played: the caller would hear a hole. The end of a turn (a mark) and a cut (a clear) begin a new stretch.
    A clear also empties the player, and what comes within FADE_S of it is the fade-out of the reply that was cut: no mark follows it, and the quiet after it is the caller's turn (24 Dec 2026: it was counted once in every call).
    `talked`: when the caller's own words were sent."""
    ends = [at for at, _ in marks] + [at + FADE_S for at in clears]
    found: list[Gap] = []
    play_until, previous = None, 0.0
    for at, alaw in media:
        if play_until is not None:
            if any(previous <= c <= at for c in clears):
                play_until = at
            elif (at - play_until) * 1000 > gap_ms and not any(previous <= e <= at for e in ends):
                found.append(Gap(call, round(play_until * 1000), round(at * 1000), round((at - play_until) * 1000), not any(play_until <= t <= at for t in talked)))
        play_until = max(play_until or at, at) + len(alaw) / 8000
        previous = at
    return found


def gaps_of(media: list[tuple[float, bytes]], marks: list[tuple[float, str]], clears: list[float], gap_ms: int) -> tuple[int, int]:
    """(how many, the longest in ms)."""
    found = holes_of(media, marks, clears, gap_ms)
    return len(found), max((g.ms for g in found), default=0)


async def one_call(url: str, token: str, caller: str, line: str, seconds: float, speech: bytes, gap_ms: int, call: int = 1) -> CallResult:
    out = CallResult()
    wire: SocketWire | None = None
    sim: PacedCaller | None = None
    began = time.monotonic()
    talked: list[float] = []
    try:
        # no proxy, and no redirect is followed (MAX_REDIRECTS in main: one connection, then an error): the address that was checked is the only one reached
        ws = await ws_client.connect(url + token, proxy=None, open_timeout=15, close_timeout=5, max_size=1_000_000)
        out.connected = True
        wire = SocketWire(ws)
        name = f"load-{uuid.uuid4().hex}"
        sim = PacedCaller(wire, call_id=name, stream_id=name, caller=caller, to=line)   # type: ignore[arg-type]
        began = time.monotonic()
        await sim.connect()
        quiet = b"\x00\x00" * (8 * QUIET_MS)
        step = 8 * 2 * FRAME_MS
        script = speech + quiet
        at = 0
        while time.monotonic() - began < seconds and wire.closed_at is None:
            await sim.say(script[at : at + step])
            if at < len(speech):
                talked.append(time.monotonic() - sim._t0)
            at = (at + step) % len(script)
        out.ended_early = wire.closed_at is not None
        if not out.ended_early:
            await sim.hang_up()
    except InvalidStatus as exc:
        out.error = f"http_{exc.response.status_code}"
    except ConnectionClosed:
        out.ended_early = True
    except Exception as exc:  # noqa: BLE001 - the class only: an error's text can carry the address, which holds the token
        out.error = exc.__class__.__name__
    finally:
        if wire is not None:
            try:
                await asyncio.wait_for(wire.wait_closed(), 8)
            except Exception as exc:  # noqa: BLE001
                out.error = out.error or f"close_{exc.__class__.__name__}"
        if sim is not None and sim._reader is not None:   # what was still on its way has been read once the socket is closed
            result = (await asyncio.gather(asyncio.wait_for(sim._reader, 2), return_exceptions=True))[0]
            if isinstance(result, BaseException) and not isinstance(result, (TimeoutError, ConnectionClosed, asyncio.CancelledError)):
                out.error = out.error or f"read_{result.__class__.__name__}"
    if sim is not None and wire is not None:
        heard = sim.heard
        out.pieces, out.bad_frames, out.frames_sent, out.frames_late = len(heard.media), len(heard.problems), sim.sent, sim.late
        out.answered = bool(heard.media)
        if heard.media:
            out.first_audio_ms = round(heard.media[0][0] * 1000)
        out.holes = holes_of(heard.media, heard.marks, heard.clears, gap_ms, talked=talked, call=call)
        out.gaps, out.longest_gap_ms = len(out.holes), max((g.ms for g in out.holes), default=0)
        out.refused = out.ended_early and not heard.media and (wire.closed_at or time.monotonic()) - began < REFUSED_WITHIN_S
    if out.connected and not out.answered and not out.refused and not out.error:
        out.error = "no_audio"
    return out


def percentile(values: list[int], q: float) -> int | None:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)] if ordered else None


@dataclass
class Report:
    calls: int
    connected: int
    answered: int
    refused: int
    ended_early: int
    first_audio_ms: dict[str, int | None]
    gaps: int
    longest_gap_ms: int
    bad_frames: int
    frames_sent: int
    frames_late: int
    errors: dict[str, int] = field(default_factory=dict)
    gap_list: list[Gap] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.answered == self.calls and not self.errors and not self.gaps and not self.bad_frames


def summarise(results: list[CallResult]) -> Report:
    first = [r.first_audio_ms for r in results if r.first_audio_ms is not None]
    errors: dict[str, int] = {}
    for r in results:
        if r.error:
            errors[r.error] = errors.get(r.error, 0) + 1
    return Report(calls=len(results), connected=sum(r.connected for r in results), answered=sum(r.answered for r in results), refused=sum(r.refused for r in results),
                  ended_early=sum(r.ended_early and r.answered for r in results), first_audio_ms={"p50": percentile(first, 0.5), "p95": percentile(first, 0.95), "max": max(first, default=None)},
                  gaps=sum(r.gaps for r in results), longest_gap_ms=max((r.longest_gap_ms for r in results), default=0), bad_frames=sum(r.bad_frames for r in results),
                  frames_sent=sum(r.frames_sent for r in results), frames_late=sum(r.frames_late for r in results), errors=errors, gap_list=[g for r in results for g in r.holes])


async def run(url: str, token: str, caller: str, line: str, *, calls: int, seconds: float, stagger_ms: int, speech: bytes, gap_ms: int) -> Report:
    async def later(i: int) -> CallResult:
        await asyncio.sleep(i * stagger_ms / 1000)
        return await one_call(url, token, caller, line, seconds, speech, gap_ms, i + 1)

    return summarise(list(await asyncio.gather(*(later(i) for i in range(calls)))))


def show(r: Report) -> str:
    f = r.first_audio_ms
    return "\n".join([
        f"calls            {r.calls}: connected {r.connected}, answered {r.answered}, refused {r.refused}, ended by the server before the time {r.ended_early}",
        f"first audio      p50 {f['p50']} ms, p95 {f['p95']} ms, max {f['max']} ms",
        f"gaps             {r.gaps} (longest {r.longest_gap_ms} ms), bad frames {r.bad_frames}",
        *(f"  call {g.call}: {g.from_ms} to {g.to_ms} ms ({g.ms} ms), {'inside an answer' if g.inside_answer else 'the caller spoke in it'}" for g in r.gap_list),
        f"our own frames   {r.frames_sent} sent, {r.frames_late} late",
        f"errors           {', '.join(f'{k} x{v}' for k, v in sorted(r.errors.items())) or 'none'}",
        "RESULT           " + ("OK" if r.ok else "NOT OK"),
    ])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True, help="the API's address: this machine or staging")
    ap.add_argument("--calls", type=int, choices=(1, 2, 5, 10, 12, 20), default=5, help="how many calls at once")
    ap.add_argument("--seconds", type=int, default=60, help="how long each call lasts (10 to 280; the server ends a call at TELEPHONY_MAX_CALL_S)")
    ap.add_argument("--stagger-ms", type=int, default=200, help="the time between two calls that begin (0 = all in one moment)")
    ap.add_argument("--gap-ms", type=int, default=60, help="a hole in the assistant's speech longer than this is a gap")
    ap.add_argument("--audio", type=Path, help="raw A-law 8 kHz speech for the caller, at most 30 s (default: a tone)")
    ap.add_argument("--providers-are-fake", action="store_true", help="you checked that the server runs with TELEPHONY_FAKE_PROVIDERS=true")
    ap.add_argument("--json", action="store_true", help="print one JSON object")
    args = ap.parse_args(argv)
    try:
        url = target(args.base_url)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if not args.providers_are_fake:
        print("REFUSED: without TELEPHONY_FAKE_PROVIDERS=true on the server these calls use the real speech and model providers and cost money. Check it, then add --providers-are-fake.", file=sys.stderr)
        return 2
    if not 10 <= args.seconds <= 280 or not 0 <= args.stagger_ms <= 5000 or args.gap_ms < 1:
        print("--seconds is 10 to 280, --stagger-ms 0 to 5000, --gap-ms at least 1", file=sys.stderr)
        return 2
    token, caller, line = (os.environ.get(n, "").strip() for n in ("VOICELINK_LOAD_TOKEN", "VOICELINK_LOAD_FROM", "VOICELINK_LOAD_TO"))
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,200}", token) or not caller or not line:
        print("set VOICELINK_LOAD_TOKEN (32 or more letters, digits, - and _), VOICELINK_LOAD_FROM and VOICELINK_LOAD_TO in the environment", file=sys.stderr)
        return 2
    speech = tone(220.0, SPEAK_MS, 8000, amplitude=0.4)
    if args.audio is not None:
        raw = args.audio.read_bytes()
        if not raw or len(raw) > 30 * 8000 or raw[:4] in (b"RIFF", b"ID3\x03", b"ID3\x04"):
            print("--audio is raw A-law 8 kHz without a header, at most 30 s", file=sys.stderr)
            return 2
        speech = voicelink.alaw_to_pcm(raw + b"\xd5" * (-len(raw) % 160))   # whole 20 ms frames
    ws_client.MAX_REDIRECTS = 1   # type: ignore[misc]
    report = asyncio.run(run(url, token, caller, line, calls=args.calls, seconds=args.seconds, stagger_ms=args.stagger_ms, speech=speech, gap_ms=args.gap_ms))
    print(json.dumps({**asdict(report), "ok": report.ok}) if args.json else show(report))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
