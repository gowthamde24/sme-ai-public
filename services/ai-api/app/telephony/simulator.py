"""A stand-in for Exotel (job phone-calls part 2): speaks the same Voicebot protocol on the other end of a `PhoneLine`, so a call can be run end to end without an account, in CI and on a laptop. It is a SANDBOX
tool: the scripted caller plays the audio it is given at real time (or faster with `pace`), presses digits, hangs up, and records what the line sent back, with the provider's own chunk rules checked on every message."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass, field
from typing import Literal

from app.telephony import exotel, plivo, voicelink
from app.telephony.pcm import tone


class QueueWire:
    """One end of an in-memory connection; `pair()` gives the two ends."""

    def __init__(self, inbox: asyncio.Queue[str | None], outbox: asyncio.Queue[str | None]) -> None:
        self._in, self._out = inbox, outbox

    async def send_text(self, data: str) -> None:
        await self._out.put(data)

    async def receive_text(self) -> str | None:
        return await self._in.get()

    def close(self) -> None:
        self._out.put_nowait(None)

    @staticmethod
    def pair() -> tuple[QueueWire, QueueWire]:
        a: asyncio.Queue[str | None] = asyncio.Queue()
        b: asyncio.Queue[str | None] = asyncio.Queue()
        return QueueWire(a, b), QueueWire(b, a)


Step = tuple[Literal["say", "wait", "dtmf", "hangup"], object]


@dataclass
class Heard:
    """What the line sent to the 'telephone'."""

    media: list[tuple[float, bytes]] = field(default_factory=list)
    marks: list[tuple[float, str]] = field(default_factory=list)
    clears: list[float] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)   # chunk rule violations and the like
    order: list[str] = field(default_factory=list)      # what arrived, in order: media | mark | clear (the Plivo simulator keeps it)

    @property
    def audio_bytes(self) -> int:
        return sum(len(p) for _, p in self.media)


class SimulatedExotel:
    """Plays the telephone side. `wire` is the end the test keeps; the line gets the other end."""

    def __init__(self, wire: QueueWire, *, rate: int = 16000, call_sid: str = "CAsim0001", stream_sid: str = "XPsim0001", from_number: str = "+919876543210", to_number: str = "+918000000000",
                 custom: dict[str, str] | None = None, pace: float = 1.0) -> None:
        self._wire, self.rate, self.pace = wire, rate, pace
        self._start = {"event": "start", "sequence_number": 1, "stream_sid": stream_sid, "start": {"stream_sid": stream_sid, "call_sid": call_sid, "account_sid": "sim", "from": from_number, "to": to_number,
                       "custom_parameters": custom or {}, "media_format": {"encoding": "raw/slin", "sample_rate": str(rate), "bit_rate": "128kbps"}}}
        self.heard = Heard()
        self._t0 = time.monotonic()
        self._reader: asyncio.Task[None] | None = None

    async def connect(self) -> None:
        await self._wire.send_text(json.dumps({"event": "connected"}))
        await self._wire.send_text(json.dumps(self._start))
        self._t0 = time.monotonic()
        self._reader = asyncio.ensure_future(self._listen())

    async def _listen(self) -> None:
        while True:
            raw = await self._wire.receive_text()
            if raw is None:
                return
            now = time.monotonic() - self._t0
            msg = json.loads(raw)
            event = msg.get("event")
            if event == "media":
                event_obj = exotel.parse(raw)
                if not isinstance(event_obj, exotel.Media):
                    self.heard.problems.append("media that does not decode")
                    continue
                if set(msg) != {"event", "stream_sid", "media"} or set(msg.get("media") or {}) != {"payload"}:
                    self.heard.problems.append("media message not in Exotel's documented shape")
                if not exotel.valid_out_chunk(event_obj.pcm):
                    self.heard.problems.append(f"chunk of {len(event_obj.pcm)} bytes")
                self.heard.media.append((now, event_obj.pcm))
            elif event == "mark":
                self.heard.marks.append((now, str(msg.get("mark", {}).get("name", ""))))
            elif event == "clear":
                self.heard.clears.append(now)

    async def say(self, pcm: bytes, *, frame_ms: int = 20) -> None:
        """Send audio the way the provider does: small frames, paced."""
        size = self.rate * 2 * frame_ms // 1000
        for i in range(0, len(pcm), size):
            frame = pcm[i : i + size]
            await self._wire.send_text(json.dumps({"event": "media", "stream_sid": self._start["stream_sid"], "media": {"chunk": i // size, "timestamp": str(i // size * frame_ms), "payload": base64.b64encode(frame).decode()}}))
            if self.pace:
                await asyncio.sleep(frame_ms / 1000 * self.pace)

    async def speak_for(self, ms: int, freq: float = 220.0) -> None:
        await self.say(tone(freq, ms, self.rate, amplitude=0.4))

    async def quiet_for(self, ms: int) -> None:
        await self.say(b"\x00\x00" * (self.rate * ms // 1000))

    async def press(self, digit: str) -> None:
        await self._wire.send_text(json.dumps({"event": "dtmf", "stream_sid": self._start["stream_sid"], "dtmf": {"digit": digit, "duration": "200"}}))

    async def hang_up(self, reason: str = "callended") -> None:
        await self._wire.send_text(json.dumps({"event": "stop", "stream_sid": self._start["stream_sid"], "stop": {"call_sid": self._start["start"]["call_sid"], "reason": reason}}))  # type: ignore[index]

    async def run(self, script: list[Step]) -> None:
        for what, arg in script:
            if what == "say":
                await self.say(arg if isinstance(arg, bytes) else tone(220.0, int(arg), self.rate, 0.4))  # type: ignore[call-overload]
            elif what == "wait":
                await self.quiet_for(int(arg))  # type: ignore[call-overload]
            elif what == "dtmf":
                await self.press(str(arg))
            elif what == "hangup":
                await self.hang_up()

    async def close(self) -> None:
        self._wire.close()
        if self._reader is not None:
            self._reader.cancel()


class SimulatedPlivo:
    """Plays the telephone side of a PLIVO call (job 3 phase A): the same scripted caller as `SimulatedExotel`, but speaking Plivo's audio-streaming protocol (app/telephony/plivo.py), as seen on real calls: `start` with
    callId / streamId / accountId / mediaFormat (no numbers, no `connected`), 20 ms `media` frames, `dtmf`, a `playedStream` for every checkpoint it is sent, a `clearedAudio` for every clear. It never sends `stop`: a hang-up
    is the socket closing, as on a real Plivo call. The messages the line sends are held to the shape Plivo accepted on real calls."""

    def __init__(self, wire: QueueWire, *, rate: int = 8000, call_id: str = "11111111-2222-3333-4444-555555555555", stream_id: str = "sid-sim-1", encoding: str = "audio/x-l16", pace: float = 1.0) -> None:
        self._wire, self.rate, self.pace, self.stream_id, self.call_id = wire, rate, pace, stream_id, call_id
        self._start = {"event": "start", "sequenceNumber": 1, "start": {"callId": call_id, "streamId": stream_id, "accountId": "MAsim", "tracks": ["inbound"], "mediaFormat": {"encoding": encoding, "sampleRate": rate}},
                       "extra_headers": ""}
        self.heard = Heard()
        self.cleared_acks = 0
        self._t0 = time.monotonic()
        self._seq = 1
        self._chunk = 0
        self._reader: asyncio.Task[None] | None = None

    async def connect(self) -> None:
        await self._wire.send_text(json.dumps(self._start))
        self._t0 = time.monotonic()
        self._reader = asyncio.ensure_future(self._listen())

    def _next(self) -> int:
        self._seq += 1
        return self._seq

    async def _listen(self) -> None:
        while True:
            raw = await self._wire.receive_text()
            if raw is None:
                return
            now = time.monotonic() - self._t0
            msg = json.loads(raw)
            event = msg.get("event")
            if event == "playAudio":
                media = msg.get("media") or {}
                parsed = base64.b64decode(media.get("payload", ""), validate=True)
                if set(msg) != {"event", "media"} or set(media) != {"contentType", "sampleRate", "payload"}:
                    self.heard.problems.append("playAudio not in the shape Plivo accepted")
                if media.get("contentType") != "audio/x-l16" or media.get("sampleRate") != self.rate:
                    self.heard.problems.append("playAudio type or rate differs from the stream's")
                if not plivo.valid_out_chunk(parsed):
                    self.heard.problems.append(f"chunk of {len(parsed)} bytes")
                self.heard.media.append((now, parsed))
                self.heard.order.append("media")
            elif event == "checkpoint":
                name = str(msg.get("name", ""))
                self.heard.marks.append((now, name))
                self.heard.order.append("mark")
                await self._wire.send_text(json.dumps({"event": "playedStream", "sequenceNumber": self._next(), "streamId": self.stream_id, "name": name}))   # "played": the pace is the line's own
            elif event == "clearAudio":
                self.heard.clears.append(now)
                self.heard.order.append("clear")
                if msg.get("streamId") != self.stream_id:
                    self.heard.problems.append("clearAudio names another stream")
                self.cleared_acks += 1
                await self._wire.send_text(json.dumps({"event": "clearedAudio", "sequenceNumber": self._next(), "streamId": self.stream_id}))

    async def say(self, pcm: bytes, *, frame_ms: int = 20) -> None:
        """Send audio the way Plivo does: 20 ms frames, paced."""
        size = self.rate * 2 * frame_ms // 1000
        for i in range(0, len(pcm), size):
            self._chunk += 1
            payload = base64.b64encode(pcm[i : i + size]).decode()
            await self._wire.send_text(json.dumps({"event": "media", "sequenceNumber": self._next(), "streamId": self.stream_id,
                                                   "media": {"track": "inbound", "timestamp": str(self._chunk * frame_ms), "chunk": self._chunk, "payload": payload}}))
            if self.pace:
                await asyncio.sleep(frame_ms / 1000 * self.pace)

    async def speak_for(self, ms: int, freq: float = 220.0) -> None:
        await self.say(tone(freq, ms, self.rate, amplitude=0.4))

    async def quiet_for(self, ms: int) -> None:
        await self.say(b"\x00\x00" * (self.rate * ms // 1000))

    async def press(self, digit: str) -> None:
        await self._wire.send_text(json.dumps({"event": "dtmf", "sequenceNumber": self._next(), "streamId": self.stream_id, "dtmf": {"track": "inbound", "digit": digit, "timestamp": "0"}}))

    async def hang_up(self, reason: str = "") -> None:
        """The caller hangs up: Plivo closes the socket. There is no `stop` message."""
        self._wire.close()

    async def run(self, script: list[Step]) -> None:
        for what, arg in script:
            if what == "say":
                await self.say(arg if isinstance(arg, bytes) else tone(220.0, int(arg), self.rate, 0.4))  # type: ignore[call-overload]
            elif what == "wait":
                await self.quiet_for(int(arg))  # type: ignore[call-overload]
            elif what == "dtmf":
                await self.press(str(arg))
            elif what == "hangup":
                await self.hang_up()

    async def close(self) -> None:
        self._wire.close()
        if self._reader is not None:
            self._reader.cancel()


class SimulatedVoicelink:
    """Plays VoiceLink's side of a WebSocket-bot call, from VoiceLink's public documentation (24 Nov 2026; NOT yet seen on a real call): `connected`, then `start` (stream_sid, call_sid, account_sid, from, to, custom_parameters,
    media_format audio/alaw 8000), 20 ms inbound `media` frames of base64 A-law, `stop` when the caller hangs up. What the line sends back is held to the documented shapes (media {payload}, mark {name}, clear {stream_sid});
    every mark we send is echoed back as a `mark` (UNVERIFIED: whether VoiceLink says "played" this way; the line has its own estimate when it does not)."""

    def __init__(self, wire: QueueWire, *, call_id: str = "vl-call-0001", stream_id: str = "stream_sim_1", caller: str = "+919000000998", to: str = "+918065590140", custom: dict[str, str] | None = None,
                 encoding: str = "audio/alaw", pace: float = 1.0, echo_marks: bool = True) -> None:
        self._wire, self.pace, self.stream_id, self.call_id, self.echo_marks = wire, pace, stream_id, call_id, echo_marks
        self.rate = 8000
        self._start = {"event": "start", "sequence_number": 0, "stream_sid": stream_id, "start": {"stream_sid": stream_id, "call_sid": call_id, "account_sid": "42", "from": caller, "to": to,
                       "custom_parameters": custom or {}, "media_format": {"encoding": encoding, "sample_rate": "8000"}}}
        self.heard = Heard()
        self.transfers: list[str] = []   # the numbers we asked it to send the call on to
        self._t0 = time.monotonic()
        self._chunk = 0
        self._reader: asyncio.Task[None] | None = None

    async def connect(self) -> None:
        await self._wire.send_text(json.dumps({"event": "connected"}))
        await self._wire.send_text(json.dumps(self._start))
        self._t0 = time.monotonic()
        self._reader = asyncio.ensure_future(self._listen())

    async def _listen(self) -> None:
        while True:
            raw = await self._wire.receive_text()
            if raw is None:
                return
            now = time.monotonic() - self._t0
            msg = json.loads(raw)
            event = msg.get("event")
            if event == "media":
                media = msg.get("media") or {}
                alaw = base64.b64decode(media.get("payload", ""), validate=True)
                if set(msg) != {"event", "media"} or set(media) != {"payload"}:
                    self.heard.problems.append("media not in the documented shape")
                if not alaw:
                    self.heard.problems.append("empty media")
                self.heard.media.append((now, alaw))
                self.heard.order.append("media")
            elif event == "mark":
                name = str((msg.get("mark") or {}).get("name", ""))
                if set(msg) != {"event", "mark"} or not name:
                    self.heard.problems.append("mark not in the documented shape")
                self.heard.marks.append((now, name))
                self.heard.order.append("mark")
                if self.echo_marks:
                    await self._wire.send_text(json.dumps({"event": "mark", "mark": {"name": name}}))
            elif event == "transfer":
                self.transfers.append(str(msg.get("target", "")))
                self.heard.order.append("transfer")
                if set(msg) != {"event", "target"}:
                    self.heard.problems.append("transfer not in the documented shape")
            elif event == "clear":
                self.heard.clears.append(now)
                self.heard.order.append("clear")
                if msg.get("stream_sid") != self.stream_id or set(msg) != {"event", "stream_sid"}:
                    self.heard.problems.append("clear not in the documented shape for this stream")

    async def say(self, pcm: bytes, *, frame_ms: int = 20) -> None:
        """Send caller audio the way VoiceLink does: 20 ms frames of base64 A-law, paced."""
        size = self.rate * 2 * frame_ms // 1000
        for i in range(0, len(pcm), size):
            self._chunk += 1
            payload = base64.b64encode(voicelink.pcm_to_alaw(pcm[i : i + size])).decode()
            await self._wire.send_text(json.dumps({"event": "media", "media": {"track": "inbound", "chunk": self._chunk, "timestamp": self._chunk * frame_ms, "payload": payload}}))
            if self.pace:
                await asyncio.sleep(frame_ms / 1000 * self.pace)

    async def speak_for(self, ms: int, freq: float = 220.0) -> None:
        await self.say(tone(freq, ms, self.rate, amplitude=0.4))

    async def quiet_for(self, ms: int) -> None:
        await self.say(b"\x00\x00" * (self.rate * ms // 1000))

    async def hang_up(self, reason: str = "") -> None:
        """The caller hangs up: VoiceLink sends `stop`, then closes the socket."""
        await self._wire.send_text(json.dumps({"event": "stop", "stop": {"callSid": self.call_id}}))
        self._wire.close()

    async def close(self) -> None:
        self._wire.close()
        if self._reader is not None:
            self._reader.cancel()
