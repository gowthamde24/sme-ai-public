# ruff: noqa: E501
"""Two numbers of ONE shop, two AI employees, both called at the same moment (25 Dec 2026): Vijaya, the main assistant, on the first and Arjun, a copy of her, on the second. The real call path from the VoiceLink socket to the
record (admission, preparation, instructions, opening, voice, tag); only the speech and model providers are fakes. No network, no real number (+00). Also: the number changes hands while a call runs, a paused copy, the switch off,
and a shop with one line for both numbers."""

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.browser_voice.limits import Limits
from app.conversation.fakes import FakeLlm, FakeStt
from app.conversation.voices import default_config
from app.telephony import gate, inbound_routes
from app.telephony.inbound_routes import InboundService
from app.telephony.live import LiveCalls
from app.telephony.simulator import QueueWire, SimulatedVoicelink
from app.telephony.voicelink_routes import VoicelinkConfig, handle
from tests.test_call_start_language import arun
from tests.test_dv_browser_voice import until
from tests.test_ph_inbound import FakeStore
from tests.test_tg_phone_greeting import voice
from tests.test_voicelink_route import TOKEN

SHOP = uuid.UUID(int=0x0B0E)
ONE, TWO = "+00100000001", "+00100000002"
CALLERS = ("+00200000001", "+00200000002")
MAIN_ID, COPY_ID = str(uuid.UUID(int=1)), str(uuid.UUID(int=2))
MAN = default_config().default_for("hi", "male")
MAIN: dict[str, Any] = {"id": MAIN_ID, "name": "Vijaya", "role_code": "receptionist", "role_title": None, "responsibilities": ["channel_phone", "enquiry_reply"], "persona_in": "my_assistant", "is_default": True, "never_say": [], "extra_instructions": "Ask the fabric first.",
                        "voices": {}, "ask_first": [], "autonomy": {}, "status": "on"}
COPY: dict[str, Any] = {**MAIN, "id": COPY_ID, "name": "Arjun", "copy": {"main_id": MAIN_ID, "main_name": "Vijaya", "voice_gender": "male", "voices": {}, "job": "Answer wholesale buyers.", "never_say": [], "rules": []}}


class Shop(FakeStore):
    """The phone server's store of the shop; who answers a number is read on every call, as in the database."""

    def __init__(self) -> None:
        super().__init__()
        self.who: dict[str, dict[str, Any]] = {TWO: COPY}
        self.prices: Any = True
        self.tags: list[tuple[uuid.UUID, str]] = []
        self.notes: dict[uuid.UUID, str | None] = {}

    def line_find(self, number: str) -> dict[str, Any] | None:
        if number not in (ONE, TWO):
            return None
        return {"tenant_id": str(SHOP), "inbound_on": True, "provider": "voicelink", "account_ref": None, "external_ref": None, "business": "Padma Silks", "assistant": "Vijaya", "line_id": str(uuid.UUID(int=int(number[-1])))}

    def employee_runtime(self, tenant: uuid.UUID, employee: uuid.UUID | None, line: str | None) -> dict[str, Any]:
        assert tenant == SHOP
        return self.who.get(str(line), MAIN)

    def call_sound(self, tenant: uuid.UUID) -> dict[str, Any]:
        return {"choices": {}, "gender": "female", "speed": 1.0, "style": "friendly", "main_language": "hi", "may_answer_prices": self.prices}

    def talk_training(self, tenant: uuid.UUID) -> dict[str, Any]:
        return {"never_say": ["sasta"]}

    def fact_pack(self, tenant: uuid.UUID) -> dict[str, Any]:
        return {"prices": [{"name": "Silk saree", "paise": 120_000, "price_paise": 120_000, "unit": "piece"}]}

    def employee_tag(self, tenant: uuid.UUID, call: uuid.UUID, employee: uuid.UUID) -> None:
        self.tags.append((call, str(employee)))

    def for_call(self, tenant: uuid.UUID) -> Any:
        row = super().for_call(tenant)
        row.note = lambda call, name, line: self.notes.__setitem__(call, name)
        return row


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """What each call was built from, in order; the recogniser and the model are fakes, everything else is the call's own."""
    seen: list[Any] = []
    real = inbound_routes.build_call_parts

    def build(service: Any, bv: Any, business: str, language: str, inputs: Any, outbound: Any = None) -> Any:
        parts, _ = real(service, bv, business, language, inputs, outbound)
        parts.stt_for, parts.llm, parts.language_ear = (lambda lang: FakeStt("नमस्ते", silence_ms=300)), FakeLlm(("जी, मैं बता देती हूँ।",)), None
        seen.append(SimpleNamespace(parts=parts, inputs=inputs, language=language))
        return parts, "fast"

    monkeypatch.setattr(inbound_routes, "build_call_parts", build)
    return seen


def server(store: Shop, *, copies_on: bool = True, lines: int = 2) -> InboundService:
    return InboundService(secret=b"", public_base="https://api.example.test", gate_settings=gate.Settings(mode="sandbox", sandbox_numbers=frozenset(CALLERS), max_concurrent=lines, outbound=False),
                          store=cast(Any, store), calls=None, cost_paise_per_minute=100, language="hi", business="Padma Silks", max_call_s=20, voicelink=VoicelinkConfig(ws_token=TOKEN), employees_on=True, employee_copies=copies_on, backchannels=False)


async def ring(svc: InboundService, live: Any, number: str, caller: str) -> tuple[SimulatedVoicelink, asyncio.Task[None]]:
    ours, theirs = QueueWire.pair()
    sim = SimulatedVoicelink(theirs, pace=0, call_id=f"call-{caller[-1]}-{uuid.uuid4().hex[:6]}", caller=caller, to=number)
    bv = voice()
    bv.limits = Limits()
    task = asyncio.ensure_future(handle(svc, bv, live, TOKEN, ours, open_timeout=2.0))
    await sim.connect()
    return sim, task


async def end(*calls: tuple[SimulatedVoicelink, asyncio.Task[None]]) -> None:
    for sim, _ in calls:
        await sim.hang_up()
    await asyncio.wait_for(asyncio.gather(*(task for _, task in calls)), 15)


def by_name(built: list[Any]) -> dict[str, Any]:
    return {str(b.inputs.assistant): b for b in built}


def opening(store: Shop, name: str) -> str:
    call = next(c for c, n in store.notes.items() if n == name)
    done = next(o for c, o, _ in store.finished if c == call)
    return str(next(t["text"] for t in done.transcript if t["who"] == "assistant"))


@arun
async def test_both_numbers_ring_at_once_and_each_is_answered_by_its_own_employee(built: list[Any]) -> None:
    store, live = Shop(), LiveCalls()
    svc = server(store)
    calls = await asyncio.gather(ring(svc, live, ONE, CALLERS[0]), ring(svc, live, TWO, CALLERS[1]))
    await until(lambda: all(sim.heard.marks for sim, _ in calls), 10)
    assert live.count() == 2, "both calls run at the same moment"
    await until(lambda: len(store.notes) == 2, 5)  # the name is written beside the greeting, not before it
    assert sorted(str(n) for n in store.notes.values()) == ["Arjun", "Vijaya"], "the live bar names who really answers, while the call runs"
    await until(lambda: any(e == COPY_ID for _, e in store.tags), 5)
    assert not store.finished, "the copy is on the record from the start, not only after the call"
    await end(*calls)

    vijaya, arjun = by_name(built)["Vijaya"], by_name(built)["Arjun"]
    # the opening each caller heard
    assert "Vijaya" in opening(store, "Vijaya") and "बोल रही हूँ" in opening(store, "Vijaya")
    assert "Arjun" in opening(store, "Arjun") and "बोल रहा हूँ" in opening(store, "Arjun") and "Vijaya" not in opening(store, "Arjun")
    # the voice
    assert arjun.inputs.stored.gender == "male" and arjun.parts.voice_for("hi") == MAN.id and vijaya.inputs.stored.gender == "female" and vijaya.parts.voice_for("hi") != MAN.id
    # the job is only the copy's; the shop's own words, facts and rules are the same for both
    a, v = arjun.parts.system_for("hi"), vijaya.parts.system_for("hi")
    assert "Answer wholesale buyers." in a and "Answer wholesale buyers." not in v
    for shared in ("Ask the fabric first.", "Silk saree", "1,200", "sasta"):
        assert shared in a and shared in v, shared
    assert arjun.inputs.pack_raw == vijaya.inputs.pack_raw and arjun.language == vijaya.language == "hi"
    # the record of each call
    assert len(store.finished) == 2 and {e for _, e in store.tags} == {MAIN_ID, COPY_ID}
    assert {store.notes[c]: e for c, e in store.tags} == {"Vijaya": MAIN_ID, "Arjun": COPY_ID}


@arun
async def test_a_number_that_changes_hands_changes_the_next_call_and_leaves_the_running_one_alone(built: list[Any]) -> None:
    store, live = Shop(), LiveCalls()
    svc = server(store)
    running = await ring(svc, live, TWO, CALLERS[0])
    await until(lambda: bool(running[0].heard.marks), 10)
    store.who = {ONE: COPY}   # the owner gives number two back to Vijaya and number one to Arjun
    following = await ring(svc, live, TWO, CALLERS[1])
    await until(lambda: bool(following[0].heard.marks), 10)
    assert [b.inputs.assistant for b in built] == ["Arjun", "Vijaya"], "the very next call, without waiting for a remembered line"
    assert "Arjun" in built[0].parts.system_for("hi") and built[0].parts.voice_for("hi") == MAN.id
    await end(running, following)


@arun
async def test_a_price_switched_off_in_the_shop_is_off_for_both(built: list[Any]) -> None:
    store, live = Shop(), LiveCalls()
    store.prices = False
    svc = server(store)
    calls = await asyncio.gather(ring(svc, live, ONE, CALLERS[0]), ring(svc, live, TWO, CALLERS[1]))
    await until(lambda: all(sim.heard.marks for sim, _ in calls), 10)
    await end(*calls)
    assert len(built) == 2 and all("1,200" not in b.parts.system_for("hi") and b.parts.tts.no_prices for b in built)


@arun
async def test_with_the_switch_off_the_main_assistant_answers_every_number_as_herself(built: list[Any]) -> None:
    store, live = Shop(), LiveCalls()
    svc = server(store, copies_on=False)
    calls = await asyncio.gather(ring(svc, live, ONE, CALLERS[0]), ring(svc, live, TWO, CALLERS[1]))
    await until(lambda: all(sim.heard.marks for sim, _ in calls), 10)
    await end(*calls)
    assert [b.inputs.assistant for b in built] == ["Vijaya", "Vijaya"] and {e for _, e in store.tags} == {MAIN_ID}
    assert built[0].inputs.employee == built[1].inputs.employee == MAIN and built[0].parts.greeting_for("hi") == built[1].parts.greeting_for("hi")


@arun
async def test_a_shop_with_one_line_takes_one_call_over_both_numbers(built: list[Any]) -> None:
    """A second number is not a second line: while Vijaya speaks on number one, a caller of number two is refused as busy (the shop buys an extra line for two calls at once)."""
    store, live = Shop(), LiveCalls()
    svc = server(store, lines=1)
    first = await ring(svc, live, ONE, CALLERS[0])
    await until(lambda: bool(first[0].heard.marks), 10)
    second = await ring(svc, live, TWO, CALLERS[1])
    await asyncio.wait_for(second[1], 10)
    assert len(store.begun) == 1 and live.count() == 1
    await end(first)
