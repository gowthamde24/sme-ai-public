"""The request with the business's words over a REAL connection, to a service on this machine that behaves badly: it never answers a close, never begins, ends a turn by itself, or refuses (review of 26 Dec 2026). A caller must not notice."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import struct
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest

from app.browser_voice.audio import FrameBus
from app.conversation import providers
from app.conversation.parts import Opens, SttEvent, TurnTimings
from app.conversation.providers import V3, Fell, SarvamRealtimeStt
from app.telephony import persona
from app.telephony.language_ear import OPENS_A_MINUTE, OPENS_APART_S
from app.telephony.voicelink import alaw_to_pcm
from app.voice.interface import VoiceError
from tests.test_call_language_ear import arun
from tests.test_call_stt_retry import conversation, talking
from tests.test_ph_call import Call, parts_for

SAID = "what time do you open?"


def loud(pcm: bytes) -> bool:
    return any(abs(x) > 200 for x in struct.unpack(f"<{len(pcm) // 2}h", pcm))


class Bad:
    """Today's request is served well. `how` one with words fares: ok | deaf (the line opens and nothing more) | silent (open, never begins) | clean / end / quiet (begins, then closes by itself, says session.end, or closes at once) | mute (begins, then never says a word) | empty (every final without a word) | busy (429). It never answers a close."""

    def __init__(self, how: str) -> None:
        self.how, self.opened, self.sound, self.gone, self.heads = how, [], {}, [], []  # type: ignore[var-annotated]

    async def __aenter__(self) -> Bad:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        providers.SARVAM_WS = f"ws://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.server.close()

    @property
    def kinds(self) -> list[bool]:
        """With words or without, in the order they came."""
        return [words for _, words in self.opened]

    async def _serve(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        with contextlib.suppress(OSError, asyncio.IncompleteReadError):
            await self._one(r, w)
        w.close()

    async def _one(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        head = await r.readuntil(b"\r\n\r\n")
        words, n = b"prompt=" in head or b"saaras%3Av4" in head or b"encoding=alaw" in head, len(self.opened)   # (the newer request)
        self.heads.append(head.split(b" ")[1].decode())
        alaw = b"encoding=alaw" in head
        self.opened.append((time.monotonic(), words))
        self.sound[n] = b""
        how = self.how if words else "ok"
        if how == "busy":
            w.write(b"HTTP/1.1 429 Too Many Requests\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await w.drain()
            return
        if how == "deaf":
            await r.read()
            return
        key = next(line.split(b": ")[1] for line in head.split(b"\r\n") if line.lower().startswith(b"sec-websocket-key"))
        accept = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11", usedforsecurity=False).digest())
        w.write(b"HTTP/1.1 101 S\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")

        def tell(**message: Any) -> None:
            raw = json.dumps(message).encode()
            w.write(bytes([0x81, len(raw)]) + raw)

        if how != "silent":
            tell(event="session.begin")
        if how == "quiet":
            w.write(b"\x88\x02\x03\xe8")
        spoke = done = False
        try:
            while True:
                first = await r.readexactly(2)
                size = first[1] & 127
                if size == 126:
                    size = struct.unpack(">H", await r.readexactly(2))[0]
                mask, body = await r.readexactly(4), await r.readexactly(size)
                if first[0] & 15 != 1:
                    if first[0] & 15 == 8 and not words:   # (a close: only today's request is answered)
                        w.write(b"\x88\x02\x03\xe8")
                        return
                    continue
                pcm = base64.b64decode(json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(body))).get("audio", ""))
                self.sound[n] += pcm
                if alaw:
                    pcm = alaw_to_pcm(pcm)
                if how in ("silent", "quiet", "mute") or done:
                    continue
                if loud(pcm) and not spoke:
                    spoke = True
                    if how in ("ok", "empty"):
                        tell(event="vad.speech_start")
                elif spoke and how in ("clean", "end"):
                    done = True
                    if how == "end":
                        tell(event="session.end")
                    else:
                        w.write(b"\x88\x02\x03\xe8")
                elif spoke and len(self.sound[n]) > (640 * 2 if alaw else 640 * 8):
                    done = True
                    tell(event="vad.speech_end")
                    tell(event="transcript.final", text="" if how == "empty" else SAID)
        finally:
            self.gone.append((n, time.monotonic()))


@pytest.fixture(autouse=True)
def alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "SARVAM_WS", providers.SARVAM_WS)   # (put back after each test)
    monkeypatch.setattr(providers, "STT_OPENS", Opens())


async def mic(level: int = 40, pieces: int = 60) -> AsyncIterator[bytes]:
    for _ in range(pieces):
        yield bytes([0, level]) * 320
        await asyncio.sleep(0.005)


def newer(fell: Fell | None = None, **more: Any) -> SarvamRealtimeStt:
    return SarvamRealtimeStt("k", language="en", hints=("saree",), fell=fell, **{"spare": V3, **more})


async def heard(stt: SarvamRealtimeStt, level: int = 40) -> list[SttEvent]:
    return [ev async for ev in stt.events(mic(level))]


@pytest.mark.parametrize("how", ["silent", "deaf"])
@arun
async def test_a_service_that_opens_and_says_nothing_costs_two_seconds_in_all(how: str) -> None:
    async with Bad(how) as service:
        began, fell = time.monotonic(), Fell()
        assert (await heard(newer(fell)))[-1].text == SAID
        assert providers.OPEN_S <= 2.0 and service.opened[1][0] - began < providers.OPEN_S + 0.5, "one limit for open and begin, and no waiting for the close"
        assert service.kinds == [True, False] and service.sound[0] == b"" and fell.yes


@pytest.mark.parametrize("how", ["silent", "clean", "end", "busy"])
@arun
async def test_in_a_whole_call_the_first_words_are_answered_before_the_check_in(how: str) -> None:
    async with Bad(how) as service:
        parts, fell = parts_for(), Fell()
        parts.stt_for = lambda lang: newer(fell)
        call = await Call(parts).start()
        await call.after_opening()
        await call.say(800)
        out = await call.result(25)
        said = [t["text"] for t in out.transcript]
        assert {SAID, "We open at nine. Come any time."} == set(said[1:3]) and said.index(persona.CALL_CHECK_IN["en"]) > 2, "today's order: heard, answered, and only then a quiet line"
        assert service.kinds[0] and not any(service.kinds[1:]), "one try with the words, the rest of the call without"


@pytest.mark.parametrize("how", ["clean", "end"])
@arun
async def test_a_turn_that_the_service_ends_without_its_words_is_heard_again_by_todays_request(how: str) -> None:
    async with Bad(how) as service:
        bus, fell = FrameBus(), Fell()
        speaking = asyncio.ensure_future(talking(bus, 60))
        assert await asyncio.wait_for(conversation(newer(fell)).listen(bus, TurnTimings()), 5) == SAID
        await speaking
        assert service.kinds == [True, False] and fell.yes and service.sound[1].startswith(service.sound[0][:1280]), "from the caller's first sound on"


@arun
async def test_a_quiet_turn_is_no_failure_but_a_service_that_ends_every_turn_is() -> None:
    async with Bad("quiet"):
        fell = Fell()
        for _ in range(providers.QUIET_ENDS - 1):
            assert await heard(newer(fell), 0) == [] and not fell.yes
        with pytest.raises(VoiceError):
            await heard(newer(fell), 0)
        assert fell.yes
    async with Bad("ok") as service:
        fell = Fell(quiet_ends=1)
        assert (await heard(newer(fell)))[-1].text == SAID and fell.quiet_ends == 0 and service.kinds == [True]


@arun
async def test_a_normal_close_that_is_not_answered_is_cut() -> None:
    async with Bad("ok") as service:
        began = time.monotonic()
        assert (await heard(newer()))[-1].text == SAID
        assert time.monotonic() - began < providers.CLOSE_S + 1.0, "the library alone waits 10 s"
        await asyncio.sleep(0.05)
        assert [n for n, _ in service.gone] == [0], "and nothing stays open"


@arun
async def test_calls_refused_in_the_same_moment_wait_a_little_and_are_all_heard() -> None:
    async with Bad("busy") as service:
        assert [(await_)[-1].text for await_ in await asyncio.gather(*(heard(newer()) for _ in range(6)))] == [SAID] * 6
        refused, again = [[at for at, words in service.opened if words is with_words] for with_words in (True, False)]
        assert len(refused) == len(again) == 6 and min(again) - min(refused) >= providers.BUSY_WAIT_S
        assert max(again) - min(again) > 0.01, "not all in the same moment"


def clocked(opens: Opens) -> Callable[[], list[float]]:
    return lambda: list(opens._at)  # noqa: SLF001


@arun
async def test_the_second_ears_spare_is_counted_and_keeps_its_distance(monkeypatch: pytest.MonkeyPatch) -> None:
    opens = Opens()
    monkeypatch.setattr(providers, "STT_OPENS", opens)
    async with Bad("silent") as service:
        monkeypatch.setattr(providers, "OPEN_S", 0.1)
        assert opens.take(OPENS_APART_S, OPENS_A_MINUTE) == 0   # (the ear asked for its first connection)
        assert (await heard(newer(counted=True)))[-1].text == SAID
        at = clocked(opens)()
        assert len(at) == 2 and at[1] - at[0] >= OPENS_APART_S - 0.01 and service.kinds == [True, False]
        for _ in range(OPENS_A_MINUTE):
            opens.note()
        with pytest.raises(VoiceError):
            await heard(newer(counted=True))
        assert service.kinds == [True, False, True], "in a crowded minute the ear leaves the turn out"
    plain = Opens()
    monkeypatch.setattr(providers, "STT_OPENS", plain)
    async with Bad("silent"):
        await heard(newer())
        assert len(clocked(plain)()) == 2, "a call's own recogniser: each connection once"
