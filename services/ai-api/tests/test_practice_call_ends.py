"""A call ends by itself after its goodbye (owner, 30 Nov 2026: a rehearsal stayed
"listening"). About a moment and a half after the closing line has played, unless the other person
starts to speak; then they are answered. Nothing more is said by the end itself."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import dataclasses
import time
from typing import Any

import pytest

from app.browser_voice.limits import Ledger, Limits, Usage
from app.browser_voice.routes import PracticeCallSession
from app.conversation.fakes import FakeLlm, FakeStt
from app.telephony.phone_llm import PhoneLlm
from tests.test_dv_browser_voice import TENANT, USER, FakeSocket, arun, fake_parts, until


def _practice(*pieces: str, grace: float = 0.4, heard: str = "No, nothing else, thank you.") -> tuple[PracticeCallSession, FakeSocket]:
    """`heard`: what the caller says. A closing turn by default: a goodbye is allowed only after a caller turn that closes (3 Dec 2026)."""
    sock = FakeSocket()
    limits = Limits(greeting=False)
    parts = dataclasses.replace(fake_parts(llm=FakeLlm(pieces)), stt_for=lambda language: FakeStt(heard, silence_ms=300))
    session = PracticeCallSession(
        sock, parts, tenant_id=TENANT, user_id=USER, language="en",
        limits=limits, ledger=Ledger(limits), usage=Usage(),
    )
    session.CLOSE_GRACE_S = grace
    session.conv.llm = PhoneLlm(
        FakeLlm(pieces), "B", lambda: "en", on_event=session.note_event)
    return session, sock


def _limits(sock: FakeSocket) -> list[str]:
    return [m["reason"] for m in sock.json if m["type"] == "limit"]


def _captions(sock: FakeSocket) -> list[str]:
    return [m["text"] for m in sock.json if m["type"] == "caption" and m["who"] == "assistant"]


@arun
async def test_after_the_goodbye_the_call_ends_by_itself_and_says_nothing_more() -> None:
    session, sock = _practice("Okay, thank you. ", "Bye!")
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    await until(lambda: "timings" in sock.types())
    answered = time.perf_counter()
    assert await asyncio.wait_for(run, 8) == "goodbye"
    took = time.perf_counter() - answered
    assert 0.3 <= took < 5, took
    assert _limits(sock) == ["goodbye"]
    assert not any("are you there" in t.lower() for t in _captions(sock))


@arun
async def test_words_in_that_moment_are_answered_and_the_call_goes_on_until_a_new_goodbye() -> None:
    session, sock = _practice("Okay, bye!", grace=1.5)
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    await until(lambda: "timings" in sock.types())
    sock.feed_speech()   # they start to speak before the end
    await until(lambda: session.usage.turns == 2, 6)
    assert _limits(sock) == [], "not ended while they were speaking"
    assert await asyncio.wait_for(run, 10) == "goodbye"
    assert _limits(sock) == ["goodbye"]


@arun
async def test_do_not_call_ends_the_call_too_and_the_rehearsal_says_what_a_real_call_does() -> None:
    session, sock = _practice("never used")
    session.conv.stt = FakeStt("don't call me again", silence_ms=300)
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    assert await asyncio.wait_for(run, 8) == "goodbye"
    assert {"type": "practice_outcome", "do_not_call": "yes"} in sock.json
    assert "will not call you again" in session.conv.session.history[-1]["content"]


@pytest.mark.parametrize("closing", [False, True])
def test_an_open_call_keeps_the_phones_silence_rules(closing: bool) -> None:
    session, _ = _practice("x")
    session.closing = closing
    expected: Any = (1e9, 1e9) if closing else PracticeCallSession.PHONE_SILENCE_S
    assert session.silence_s == expected


@arun
async def test_a_rehearsal_says_what_a_real_call_would_add_to_today() -> None:
    session, sock = _practice("We will check and get back to you. ", "Anything else?")
    assert await session.note_follow_up() is True
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    await until(lambda: "timings" in sock.types())
    await until(lambda: any(m.get("follow_up") for m in sock.json))
    assert {"type": "practice_outcome", "follow_up": "question", "with": "team"} in sock.json
    sock.inbox.put_nowait(("close", None))
    await run
