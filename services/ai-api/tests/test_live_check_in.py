"""23 Dec 2026 (owner, Kannada, live talk): "are you there?" came while the owner was talking. It now waits while somebody is heard or their words are still being written down, stops the moment they start to talk,
and throws nothing they said away. Real silence still gets it, once. A phone call keeps its own rules."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest

from app.browser_voice import session as session_module
from app.browser_voice.audio import FrameBus
from app.browser_voice.limits import Ledger, Limits, Usage
from app.browser_voice.session import VoiceSession
from app.conversation import turntaking as tt
from app.conversation.fakes import FakeStt, FakeTts, silence, tone
from app.conversation.parts import SttEvent
from tests.test_dv_browser_voice import TENANT, USER, FakeSocket, arun, fake_parts, until


@pytest.fixture(autouse=True)
def short_times(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """8 s and 30 s become 0.3 s and 6 s (the session looks once a second)."""
    monkeypatch.setattr(tt, "CHECK_IN_AFTER_S", 0.3)
    monkeypatch.setattr(tt, "END_AFTER_S", 6.0)
    yield


def session_with(sock: FakeSocket, stt: Any, *, language: str = "en", tts: Any = None, kind: type[VoiceSession] = VoiceSession) -> VoiceSession:
    parts = fake_parts(tts=tts)
    parts.stt_for = lambda _language: stt
    lim = Limits(greeting=False)
    session = kind(sock, parts, tenant_id=TENANT, user_id=USER, language=language, limits=lim, ledger=Ledger(lim), usage=Usage())
    session.idle_s = 16
    return session


def said(sock: FakeSocket) -> list[str]:
    return [m["text"] for m in sock.json if m["type"] == "caption" and m["who"] == "assistant"]


def heard(sock: FakeSocket) -> list[str]:
    return [m["text"] for m in sock.json if m["type"] == "caption" and m["who"] == "user" and m["final"]]


async def talk(sock: FakeSocket, seconds: float) -> None:
    for _ in range(int(seconds / 0.02)):
        sock.inbox.put_nowait(("bytes", tone(20)))
        await asyncio.sleep(0.02)


async def leave(sock: FakeSocket, run: asyncio.Future[str]) -> None:
    sock.inbox.put_nowait(("close", None))
    await run


SENTENCES = [
    ("en", "I want to know what is waiting for me and who I should call first"),
    ("te", "నాకు ఈ రోజు ఎవరికి కాల్ చేయాలో చెప్పండి"),
    ("hi", "मुझे बताइए कि आज किसको कॉल करना है"),
    ("kn", "ಇವತ್ತು ಯಾರಿಗೆ ಕಾಲ್ ಮಾಡಬೇಕು ಅಂತ ಹೇಳಿ"),
]


@pytest.mark.parametrize(("language", "words"), SENTENCES)
def test_a_long_sentence_is_never_talked_over(language: str, words: str) -> None:
    """The recogniser says nothing between the start and the end of the sentence, so its silence looked like the person's."""

    @arun
    async def scene() -> None:
        sock = FakeSocket()
        run = asyncio.ensure_future(session_with(sock, FakeStt(words, silence_ms=300), language=language).run())
        await talk(sock, 2.6)
        assert not said(sock), "not one word while they talk"
        for _ in range(30):
            sock.inbox.put_nowait(("bytes", silence(20)))
        await until(lambda: "timings" in sock.types())
        assert heard(sock) == [words] and tt.CHECK_IN[language] not in said(sock)
        await leave(sock, run)

    scene()


@arun
async def test_words_that_are_still_being_written_down_are_waited_for() -> None:
    mp = pytest.MonkeyPatch()
    mp.setattr(session_module, "CHECK_IN_VOICE_S", 0.0)   # only the waiting words hold the line back here
    sock = FakeSocket()
    run = asyncio.ensure_future(session_with(sock, FakeStt("what time do you open?", final_delay=2.4, silence_ms=300)).run())
    sock.feed_speech(speech_ms=400)
    await until(lambda: "timings" in sock.types())
    assert heard(sock) == ["what time do you open?"] and tt.CHECK_IN["en"] not in said(sock)
    await leave(sock, run)
    mp.undo()


class NoWordsStt(FakeStt):
    """A noise: the recogniser hears it start and stop and never sends any words."""

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        async for ev in super().events(frames):
            if ev.kind == "final":
                await asyncio.sleep(60)
            yield ev


@arun
async def test_a_noise_that_never_gets_words_does_not_stop_the_question_for_ever() -> None:
    mp = pytest.MonkeyPatch()
    mp.setattr(session_module, "CHECK_IN_WORDS_WAIT_S", 1.5)
    sock = FakeSocket()
    run = asyncio.ensure_future(session_with(sock, NoWordsStt(silence_ms=300)).run())
    sock.feed_speech(speech_ms=400)
    await until(lambda: tt.CHECK_IN["en"] in said(sock), seconds=6)
    await leave(sock, run)
    mp.undo()


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_real_silence_still_gets_the_question_once_in_their_language(language: str) -> None:
    @arun
    async def scene() -> None:
        sock = FakeSocket()
        run = asyncio.ensure_future(session_with(sock, FakeStt(), language=language).run())
        for _ in range(100):
            sock.inbox.put_nowait(("bytes", silence(20)))   # an open microphone in a quiet room
        assert await asyncio.wait_for(run, 12) == "idle"
        assert said(sock).count(tt.CHECK_IN[language]) == 1 and "audio_stop" not in sock.types()

    scene()


class SlowReadStt:
    """The recogniser hears the first loud frame, says so, and is busy for a moment before it reads on: what the person says meanwhile waits in our own queue."""

    sample_rate = 16000

    def __init__(self) -> None:
        self.loud = 0

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        async for frame in frames:
            if not any(frame):
                if self.loud:
                    yield SttEvent("speech_end")
                    yield SttEvent("final", "call Ravi first")
                    return
                continue
            self.loud += 1
            if self.loud == 1:
                yield SttEvent("speech_start")
                await asyncio.sleep(0.6)


@arun
async def test_a_person_who_starts_to_talk_as_the_question_begins_stops_it_and_loses_no_word() -> None:
    sock, stt = FakeSocket(), SlowReadStt()
    tts = FakeTts(chunks=12, chunk_gap=0.05, chunk_ms=100)
    run = asyncio.ensure_future(session_with(sock, stt, tts=tts).run())
    await until(lambda: bool(sock.audio))
    assert said(sock) == [tt.CHECK_IN["en"]]
    await talk(sock, 0.5)
    chunks_after = len(sock.audio)
    assert "audio_stop" in sock.types(), "the browser is told to stop what it still had"
    await asyncio.sleep(0.4)
    assert len(sock.audio) == chunks_after < 12, "and nothing more of the question is sent"
    sock.inbox.put_nowait(("bytes", silence(20)))
    await until(lambda: "timings" in sock.types())
    assert stt.loud == 25, "every one of the 25 pieces they said reached the recogniser"
    assert heard(sock) == ["call Ravi first"]
    await leave(sock, run)


class PhoneLike(VoiceSession):
    silence_s = (0.3, 30.0)


@arun
async def test_a_phone_call_keeps_its_own_check_in() -> None:
    sock = FakeSocket()
    run = asyncio.ensure_future(session_with(sock, FakeStt("hello", silence_ms=300), kind=PhoneLike).run())
    await talk(sock, 1.6)
    assert tt.CHECK_IN["en"] in said(sock), "a call's timings are untouched by the live talk rule"
    await leave(sock, run)


def test_heard_within_counts_from_the_last_loud_sound() -> None:
    now = [10.0]
    bus = FrameBus(lambda: now[0])
    bus.push(silence(20))
    assert not bus.heard_within(2.0)
    bus.push(tone(20))
    now[0] = 11.9
    bus.push(silence(20))
    assert bus.heard_within(2.0)
    now[0] = 12.1
    assert not bus.heard_within(2.0)
