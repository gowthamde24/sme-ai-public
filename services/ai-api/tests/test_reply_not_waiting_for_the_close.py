"""1 Dec 2026: after the final words the loop waited for the recogniser's connection to finish closing (a closing handshake: a network round trip) before the reply could start. The close now goes on behind the
reply. It must still finish, its failure must not cost the turn, and the next listening must never overlap it (two senders on the same audio would lose the start of what the caller says next)."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

import pytest

from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
from app.conversation.parts import SttEvent, TurnTimings
from app.conversation.pipeline import Conversation, Session  # type: ignore[attr-defined]


class SlowToClose(FakeStt):
    """A recogniser whose connection takes `close_s` to close, and can fail while closing."""

    def __init__(self, close_s: float, fails: bool = False) -> None:
        super().__init__()
        self.close_s, self.fails = close_s, fails
        self.story: list[str] = []
        self.opened = 0

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        self.opened += 1
        me = self.opened
        self.story.append(f"open {me}")
        try:
            async for ev in super().events(frames):
                yield ev
        finally:
            await asyncio.sleep(self.close_s)
            self.story.append(f"closed {me}")
            if self.fails:
                raise RuntimeError("the closing handshake failed")


def talk(stt: FakeStt) -> Conversation:
    return Conversation(stt=stt, llm=FakeLlm(("Okay. ",)), tts=FakeTts(chunks=1, chunk_ms=20), playout=FakePlayout(), session=Session(system="s", language="te"), models={"fast": "m", "strong": "m"})


def test_the_words_are_handed_over_without_waiting_for_the_close_and_the_close_still_finishes() -> None:
    async def run() -> None:
        stt = SlowToClose(0.4)
        conv = talk(stt)
        began = time.perf_counter()
        said = await conv.listen(FakeAudioSource(), TurnTimings())
        waited = time.perf_counter() - began
        assert said and waited < 0.2, waited
        assert stt.story == ["open 1"], "the close is still going on"
        await asyncio.sleep(0.5)
        assert stt.story == ["open 1", "closed 1"]

    asyncio.run(run())


def test_the_next_listening_waits_for_the_last_close() -> None:
    async def run() -> None:
        stt = SlowToClose(0.2)
        conv = talk(stt)
        assert await conv.listen(FakeAudioSource(), TurnTimings())
        assert await conv.listen(FakeAudioSource(), TurnTimings())
        await asyncio.sleep(0.3)
        assert stt.story == ["open 1", "closed 1", "open 2", "closed 2"], stt.story

    asyncio.run(run())


def test_a_close_that_never_ends_does_not_leave_the_assistant_deaf(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        stt = SlowToClose(30.0)
        conv = talk(stt)
        monkeypatch.setattr(Conversation, "STT_CLOSE_WAIT_S", 0.1, raising=False)
        assert await conv.listen(FakeAudioSource(), TurnTimings())
        began = time.perf_counter()
        assert await asyncio.wait_for(conv.listen(FakeAudioSource(), TurnTimings()), 2.0)
        assert 0.05 < time.perf_counter() - began < 1.0 and stt.opened == 2

    asyncio.run(run())


def test_a_close_that_fails_does_not_cost_the_turn() -> None:
    async def run() -> None:
        stt = SlowToClose(0.05, fails=True)
        conv = talk(stt)
        assert await conv.listen(FakeAudioSource(), TurnTimings())
        await asyncio.sleep(0.15)
        assert await conv.listen(FakeAudioSource(), TurnTimings())

    asyncio.run(run())
