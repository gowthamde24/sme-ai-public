"""A paused business: the caller hears one polite sentence, nothing is charged, and Pause and Go live reach the next call (26 Dec 2026)."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.browser_voice.limits import Limits
from app.telephony import closed_line, inbound_store
from app.telephony.inbound_routes import InboundService
from app.telephony.line_limits import WorkspaceLines
from app.telephony.simulator import QueueWire, SimulatedVoicelink
from app.telephony.voicelink_routes import handle
from app.voice.budget import FixedBudget
from tests.test_dv_browser_voice import arun
from tests.test_general_rules import FACTS
from tests.test_ph_inbound import FakeStore, fake_parts
from tests.test_price_when_asked import call
from tests.test_voicelink_route import CALL, LINE, OWNER, TENANT, TOKEN, VL_LINE, service

PAUSED = {**VL_LINE, "inbound_on": False, "business": "Lakshmi Silks"}


class Voice:
    """Speaks 300 ms, or fails, or never starts."""

    sample_rate = 24000

    def __init__(self, how: str = "ok") -> None:
        self.how, self.said, self.primary_chars = how, list[tuple[str, str]](), 0
        self.allowed: int | None = None

    def set_primary_budget(self, budget: int) -> None:
        self.allowed = budget

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        self.said.append((text, language))
        if self.how == "fails":
            raise RuntimeError("no voice")
        if self.how == "hangs":
            await asyncio.sleep(30)
        self.primary_chars += len(text)
        for _ in range(3):
            yield b"\x10\x10" * 2400


@pytest.fixture(autouse=True)
def fresh_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(closed_line, "CAP", closed_line.Cap())


async def ring(voice: Voice, line: dict[str, Any] | None, *, live: Any = None, svc: InboundService | None = None, **sim_kw: Any) -> tuple[SimulatedVoicelink, FakeStore, float]:
    svc = svc or service()
    store = FakeStore()
    store.line = cast(Any, line)
    svc.store = cast(Any, store)
    svc.gate_settings = cast(Any, svc.gate_settings.__class__(**{**svc.gate_settings.__dict__, "max_concurrent": 4}))

    def parts_for(*args: Any) -> Any:
        parts, model = fake_parts(*args)
        parts.tts = cast(Any, voice)
        return parts, model

    svc.parts_for = cast(Any, parts_for)
    ours, theirs = QueueWire.pair()
    sim = SimulatedVoicelink(theirs, **{"pace": 0, "call_id": CALL, "caller": OWNER, "to": LINE, **sim_kw})
    began = time.monotonic()
    task = asyncio.ensure_future(handle(svc, SimpleNamespace(limits=Limits()), live, TOKEN, ours, open_timeout=2.0))
    await sim.connect()
    await asyncio.wait_for(task, 20)
    return sim, store, time.monotonic() - began


@arun
async def test_a_paused_shop_says_one_sentence_and_the_call_ends_without_a_row() -> None:
    for line in (PAUSED, {**PAUSED, "inbound_on": True, "kyc_blocked": True}, {**PAUSED, "inbound_on": True, "wallet_inbound_blocked": True}):
        voice, svc = Voice(), service()
        svc.budget = budget = FixedBudget(10_000)
        sim, store, _ = await ring(voice, line, svc=svc)
        assert voice.said == [("Hello, this is Lakshmi Silks. We can't take your call right now. Please call again later.", "en")]
        assert sim.heard.audio_bytes > 0 and sim.heard.problems == []
        assert store.begun == [] and store.finished == [], "no call row: nothing is charged"
        assert budget.used == len(voice.said[0][0]) and voice.allowed == 2 * len(voice.said[0][0]), "only this sentence counts against the day's characters"


@arun
async def test_the_other_refusals_stay_silent() -> None:
    for line, kw in ((None, {}), ({**PAUSED, "provider": "plivo"}, {}), (PAUSED, {"caller": "+919000000001"}), (PAUSED, {"encoding": "audio/x-l16"})):
        voice = Voice()
        sim, _, _ = await ring(voice, line, **cast(Any, kw))
        assert voice.said == [] and sim.heard.audio_bytes == 0


@arun
async def test_a_voice_that_fails_or_does_not_start_ends_the_call_within_seconds() -> None:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(closed_line, "VOICE_WAIT_S", 0.3)
        for how in ("fails", "hangs"):
            sim, store, took = await ring(Voice(how), PAUSED)
            assert sim.heard.audio_bytes == 0 and store.begun == [] and took < 5
    assert closed_line.CAP._now == 0, "and its place is free again"


@arun
async def test_a_flood_and_full_lines_get_no_sentence() -> None:
    voice = Voice()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(closed_line, "PER_MINUTE", 2)
        for _ in range(3):
            await ring(voice, PAUSED)
    assert len(voice.said) == 2
    closed_line.CAP = closed_line.Cap()
    busy = Voice()
    await ring(busy, PAUSED, live=SimpleNamespace(count=lambda: 3, count_for_tenant=lambda _: 0))
    assert busy.said == [], "the last free place is a real caller's"


def test_the_cap_counts_per_number_and_minute_and_two_at_once() -> None:
    now = [100.0]
    cap = closed_line.Cap(lambda: now[0])
    assert cap.take("a", 0, 10) and cap.take("b", 0, 10) and not cap.take("c", 0, 10)
    cap.give_back()
    cap.give_back()
    for _ in range(closed_line.PER_MINUTE - 1):
        assert cap.take("a", 0, 10)
        cap.give_back()
    assert not cap.take("a", 0, 10) and cap.take("d", 0, 10)
    cap.give_back()
    now[0] += 61
    assert cap.take("a", 0, 10) and list(cap._at) == ["a"], "and old numbers are forgotten"


def test_one_number_gets_two_hundred_sentences_a_day() -> None:
    now = [100.0]
    cap = closed_line.Cap(lambda: now[0])

    def said(line: str, tries: int) -> int:
        count = 0
        for _ in range(tries):
            now[0] += 11   # under six a minute
            if cap.take(line, 0, 10):
                cap.give_back()
                count += 1
        return count

    assert closed_line.PER_DAY == 200 and said("a", 260) == 200
    assert said("b", 5) == 5, "another number has its own day"
    now[0] = 99.0 + closed_line.DAY_S   # the first sentence was at 111
    assert said("a", 1) == 0, "refused until 24 hours after its first sentence"
    assert said("a", 3) == 3, "then it speaks again"
    now[0] += 2 * closed_line.DAY_S
    assert said("c", 1) == 1 and list(cap._day) == ["c"], "and old numbers are forgotten"


@arun
async def test_after_the_days_sentences_the_call_ends_without_a_word() -> None:
    voice = Voice()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(closed_line, "PER_DAY", 1)
        first, _, _ = await ring(voice, PAUSED)
        second, store, _ = await ring(voice, PAUSED)
    assert first.heard.audio_bytes > 0 and second.heard.audio_bytes == 0
    assert len(voice.said) == 1 and store.begun == [] and closed_line.CAP._now == 0


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_the_calls_own_voice_check_lets_the_sentence_through(language: str) -> None:
    from app.telephony import promises

    text = closed_line.sentence(language, "Lakshmi Silks")
    _, voice, heard = call(language, None, raw=FACTS, business="Lakshmi Silks")
    voice.stream(text, language)
    assert heard.said == [text]
    assert "?" not in text and not promises.follow_up_promised([text]), "no question and no promise"


class Rpc:
    def __init__(self) -> None:
        self.on, self.slow, self.asked = True, 0.0, 0

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        if function == "phone_workspace_lines":
            return 1
        self.asked += 1
        on = self.on
        time.sleep(self.slow)
        return {**VL_LINE, "inbound_on": on}


def test_pause_and_go_live_reach_the_next_call_after_fifteen_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(inbound_store, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    rpc = Rpc()
    store = inbound_store.InboundStore(cast(Any, rpc), cast(Any, SimpleNamespace(token=lambda: "t")), workspace_lines=WorkspaceLines(rpc, lambda: "t"))

    def on() -> Any:
        found = store.line_find(LINE)
        assert found is not None and found["lines"] == 1 and found["tenant_id"] == str(TENANT)
        return found["inbound_on"]

    assert on() is True
    rpc.on = False
    clock[0] += 14
    assert on() is True and rpc.asked == 1
    clock[0] += 2
    assert on() is False and on() is False and rpc.asked == 2, "read again once"
    rpc.on = True
    clock[0] += 16
    assert on() is True
    rpc.on, rpc.slow = False, 0.8
    clock[0] += 16
    began = time.monotonic()
    assert on() is True and time.monotonic() - began < 0.75, "a slow database: the row we have, after half a second"
    began = time.monotonic()
    assert on() is True and time.monotonic() - began < 0.2, "and the same call does not wait again"
    time.sleep(0.6)
    assert on() is False, "the late answer is there for the next call"
