"""A caller who asks for a person is connected to the owner's phone (CALL_HAND_OVER, 26 Dec 2026): when it is done and when it is the call-back as before, against a FAKE VoiceLink that knows the documented `transfer`
message and, like the documentation, answers nothing to it. What the real one does afterwards is not known."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

import pytest

from app.browser_voice.session import Parts
from app.conversation.fakes import FakeLlm, FakeStt, FakeTts
from app.telephony import exotel, hand_over, persona, voicelink
from app.telephony.repository import NotPossibleError, OwnLineError
from app.telephony.service import CallsService
from app.telephony.simulator import SimulatedVoicelink
from tests.fakes import TENANT_A, auth, make_client
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_calls_api import FakeCallsRepo
from tests.test_ph_inbound import FakeStore
from tests.test_voicelink_route import OWNER, TENANT, TOKEN, VL_LINE, _call, service

PHONE = "+919000000011"
SETTING: dict[str, Any] = {"enabled": True, "phone": PHONE, "days": [1, 2, 3, 4, 5, 6, 7], "from_minute": 0, "to_minute": 1440}
MONDAY_NOON = datetime(2026, 12, 28, 6, 30, tzinfo=UTC)   # 12:00 in India


@pytest.fixture(autouse=True)
def nobody_sent_yet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hand_over, "RECENT", hand_over.Recent())


# ---------------------------------------------------------------------------------------------------------------- the rule
def test_a_phone_gets_one_caller_in_two_minutes() -> None:
    now = [100.0]
    recent = hand_over.Recent(lambda: now[0])
    assert recent.take(PHONE) and not recent.take(PHONE) and recent.take("+919000000012"), "another shop's phone is not held up"
    now[0] += 119
    assert not recent.take(PHONE), "and asking does not make the time longer"
    now[0] += 1
    assert recent.take(PHONE) and list(recent._at) == [PHONE], "older ones are forgotten"


def ask(now: datetime = MONDAY_NOON, *, caller: str | None = "+919000000001", line: str | None = "+918065590140", **changed: Any) -> str | None:
    return hand_over.target({**SETTING, "days": [1], "from_minute": 600, "to_minute": 1140, **changed}, now, caller=caller, line=line)


def test_the_phone_is_given_only_on_the_chosen_days_and_hours_in_india() -> None:
    assert ask() == PHONE
    assert ask(datetime(2026, 12, 28, 4, 30, tzinfo=UTC)) == PHONE, "10:00, the first minute"
    assert ask(datetime(2026, 12, 28, 4, 29, tzinfo=UTC)) is None, "9:59"
    assert ask(datetime(2026, 12, 28, 13, 30, tzinfo=UTC)) is None, "19:00, the end is not included"
    assert ask(datetime(2026, 12, 29, 6, 30, tzinfo=UTC)) is None, "Tuesday"
    assert ask(datetime(2026, 12, 27, 20, 0, tzinfo=UTC), from_minute=0, to_minute=1440) == PHONE, "Sunday evening in UTC is Monday in India"


def test_nothing_else_is_ever_called() -> None:
    assert ask(enabled=False) is None and ask(enabled="yes") is None
    assert ask(phone=None) is None and ask(phone="9000000011") is None and ask(phone="+914045903172") is None and ask(phone="+491701234567") is None
    assert ask(caller=PHONE) is None, "the caller is that phone"
    assert ask(line=PHONE) is None, "the number that was called"
    assert hand_over.target(None, MONDAY_NOON, caller=None, line=None) is None


def test_the_message_is_the_documented_one_and_only_voicelink_has_it() -> None:
    from app.telephony.wire import EXOTEL, PLIVO, VOICELINK

    assert json.loads(voicelink.transfer_message(PHONE)) == {"event": "transfer", "target": "9000000011"}
    assert VOICELINK.transfer_message is not None and EXOTEL.transfer_message is None and PLIVO.transfer_message is None
    assert isinstance(voicelink.parse('{"event": "transfer", "target": "9000000011"}'), exotel.Unknown), "an echo of it is nothing the call acts on"


def test_every_language_has_the_sentences_and_none_says_that_somebody_will_answer() -> None:
    for lines in (hand_over.TRYING, hand_over.TRYING_NO_NUMBER, hand_over.NOT_CONNECTED, hand_over.NOT_CONNECTED_NO_NUMBER):
        assert set(lines) == {"en", "te", "hi", "kn"}
    assert hand_over.trying("en", no_number=False) == "One moment, I'm trying to connect you. If nobody picks up, we will call you back."
    assert "call you back" not in hand_over.trying("en", no_number=True) + hand_over.not_connected("en", no_number=True), "a hidden number cannot be called back"


# ---------------------------------------------------------------------------------------------------------------- whole calls
class Store(FakeStore):
    def __init__(self, setting: Any) -> None:
        super().__init__(line=VL_LINE)
        self.setting, self.read = setting, 0

    def hand_over(self, tenant_id: Any) -> Any:
        assert tenant_id == TENANT
        self.read += 1
        if isinstance(self.setting, Exception):
            raise self.setting
        return self.setting


def asks_for_a_person(bv: Any, business: str, language: str, llm_choice: str) -> tuple[Parts, str]:
    return Parts(stt_for=lambda lang: FakeStt("I want to talk to a person", silence_ms=300), tts=FakeTts(chunks=3, chunk_ms=100), llm=FakeLlm(("We open at nine.",)), system_for=lambda lang: "system",
                 greeting_for=lambda lang: persona.opening_line(lang, business=business, assistant=None, customer=None, inbound=True), models={"fast": "fast", "strong": "fast"}), "fast"


@contextmanager
def lines_of(name: str) -> Iterator[list[str]]:
    said: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: said.append(record.getMessage())  # type: ignore[method-assign]
    logger = logging.getLogger(name)
    before = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        yield said
    finally:
        logger.removeHandler(handler)
        logger.setLevel(before)


async def asked(store: Store, *, on: bool = True, **sim: Any) -> tuple[SimulatedVoicelink, asyncio.Task[None]]:
    svc = service(store=store)
    svc.parts_for, svc.hand_over_on = asks_for_a_person, on
    simulated, task = await _call(svc, TOKEN, **sim)
    await until(lambda: bool(simulated.heard.marks), 5)
    await simulated.speak_for(600)
    await simulated.quiet_for(700)
    return simulated, task


def spoken(store: Store) -> str:
    return " ".join(t["text"] for t in store.finished[0][1].transcript if t["who"] == "assistant")


@arun
async def test_the_caller_hears_the_honest_sentence_then_the_transfer_is_asked_for_and_the_to_do_stays() -> None:
    store = Store(SETTING)
    with lines_of("app.telephony.line") as log:
        sim, task = await asked(store)
        await until(lambda: bool(sim.transfers), 10)
        media = len(sim.heard.media)
        order = list(sim.heard.order)
        await sim.speak_for(600)   # two people talking now
        await sim.quiet_for(700)
        await asyncio.sleep(0.5)
        assert len([m for m in sim.heard.media[media:]]) == 0, "the assistant is silent after the request"
        await sim.hang_up()
        await asyncio.wait_for(task, 10)
    assert sim.transfers == ["9000000011"] and sim.heard.problems == []
    assert order[-1] == "transfer" and order[-2] == "mark", "the sentence was played before the request"
    result = store.finished[0][1]
    assert hand_over.TRYING["en"] in spoken(store) and persona.HANDOVER_ACK["en"] not in spoken(store)
    assert result.handover and result.category == "call_back_later" and result.end_reason == "handover", "the to-do is there: nobody knows whether somebody picked up"
    assert "please check" in result.captured["your_phone"]
    assert len([t for t in result.transcript if t["who"] == "caller"]) == 1, "nothing said after the request is written down"
    text = " ".join(log)
    assert "phone_transfer requested provider=voicelink" in text and "phone_transfer_event name=stop after_ms=" in text and "phone_transfer_event name=media after_ms=" in text
    assert "9000000011" not in text and OWNER[3:] not in text


@arun
async def test_still_our_call_after_a_while_the_assistant_says_it_did_not_work_and_ends_it() -> None:
    store = Store(SETTING)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(hand_over, "BACK_AFTER_S", 1.0)
        sim, task = await asked(store)
        await asyncio.wait_for(task, 20)
    result = store.finished[0][1]
    assert sim.transfers == ["9000000011"], "one try"
    assert hand_over.NOT_CONNECTED["en"] in spoken(store) and result.handover and result.end_reason == "handover"
    assert result.captured["your_phone"] == "we could not connect the caller"


@arun
async def test_a_caller_who_comes_back_from_the_owners_phone_is_not_sent_there_again() -> None:
    first, second = Store(SETTING), Store(SETTING)
    sim, task = await asked(first)
    await until(lambda: bool(sim.transfers), 10)
    back, again = await asked(second)   # the phone forwarded the call to the assistant while the first one is still open
    await asyncio.wait_for(again, 20)
    assert back.transfers == [] and persona.HANDOVER_ACK["en"] in spoken(second) and "trying to connect" not in spoken(second)
    assert second.finished[0][1].handover, "the to-do stays"
    await sim.hang_up()
    await asyncio.wait_for(task, 10)
    assert first.finished[0][1].handover


@pytest.mark.parametrize(("setting", "on"), [(SETTING, False), (None, True), ({**SETTING, "enabled": False}, True), ({**SETTING, "phone": OWNER}, True), (RuntimeError("no such function"), True)],
                         ids=["switch off", "not chosen", "turned off", "the caller's own phone", "unreadable"])
def test_otherwise_it_is_the_call_back_as_before(setting: Any, on: bool) -> None:
    @arun
    async def run() -> None:
        store = Store(setting)
        sim, task = await asked(store, on=on)
        await asyncio.wait_for(task, 20)
        result = store.finished[0][1]
        assert sim.transfers == [] and result.handover and result.end_reason == "handover" and "your_phone" not in result.captured
        assert "trying to connect" not in spoken(store) and store.read == (1 if on else 0), "with the switch off nothing is even read"

    run()


# ---------------------------------------------------------------------------------------------------------------- the setting
URL = f"/v1/tenants/{TENANT_A.id}/calls/hand-over"
GOOD: dict[str, Any] = {"enabled": True, "phone": "90000 00011", "days": [1, 2, 6], "from_minute": 600, "to_minute": 1140}


class Repo(FakeCallsRepo):
    def __init__(self) -> None:
        super().__init__()
        self.saved: list[tuple[Any, ...]] = []
        self.reads = 0
        self.own_line = False
        self.others_line = False

    def hand_over_get(self, token: str, tenant_id: Any) -> dict[str, Any]:
        self.reads += 1
        return {"enabled": False, "phone": None, "days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140, "updated_at": None}

    def hand_over_set(self, token: str, tenant_id: Any, enabled: bool, phone: str | None, days: list[int], from_minute: int, to_minute: int) -> dict[str, Any]:
        if self.own_line:
            raise OwnLineError("SM524")
        if self.others_line:
            raise NotPossibleError("SM525")
        self.saved.append((enabled, phone, days, from_minute, to_minute))
        return {"enabled": enabled, "phone": phone, "days": days, "from_minute": from_minute, "to_minute": to_minute, "updated_at": "2026-12-26T10:00:00+00:00"}


def api(repo: Repo, *, on: bool = True) -> Any:
    c, _ = make_client(calls=CallsService(repo, hand_over_on=on))
    return c


def test_owner_and_admin_read_it_and_only_the_owner_saves_it() -> None:
    repo = Repo()
    c = api(repo)
    for who in ("a_owner", "a_admin"):
        got = c.get(URL, headers=auth(who))
        assert got.status_code == 200 and got.json()["available"] is True and got.json()["enabled"] is False, who
    assert c.get(URL, headers=auth("a_sales")).status_code == 403
    for who in ("a_admin", "a_sales", "a_viewer"):
        assert c.put(URL, json=GOOD, headers=auth(who)).status_code == 403, who
    assert c.put(URL, json=GOOD, headers=auth("b_owner")).status_code in (403, 404), "not another workspace's Owner"
    assert repo.saved == []
    got = c.put(URL, json=GOOD, headers=auth("a_owner"))
    assert got.status_code == 200 and got.json()["phone"] == PHONE and repo.saved == [(True, PHONE, [1, 2, 6], 600, 1140)]


def test_while_the_deployment_has_it_off_nothing_is_read_or_saved() -> None:
    repo = Repo()
    c = api(repo, on=False)
    assert c.get(URL, headers=auth("a_owner")).json()["available"] is False and repo.reads == 0
    got = c.put(URL, json=GOOD, headers=auth("a_owner"))
    assert got.status_code == 409 and got.json()["error"]["code"] == "hand_over_unavailable" and repo.saved == []


def test_a_wrong_number_or_wrong_hours_are_refused_in_words() -> None:
    repo = Repo()
    c = api(repo)
    for phone in (None, "", "12345", "040 4590 3172", "+49 170 1234567"):
        got = c.put(URL, json={**GOOD, "phone": phone}, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "not_a_mobile", phone
    assert c.put(URL, json={**GOOD, "from_minute": 1140, "to_minute": 600}, headers=auth("a_owner")).json()["error"]["code"] == "hours_wrong"
    wrong: list[dict[str, object]] = [{"days": []}, {"days": [0]}, {"days": [8]}, {"enabled": "yes"}, {"to_minute": 1441}, {"extra": 1}]
    for bad in wrong:
        assert c.put(URL, json={**GOOD, **bad}, headers=auth("a_owner")).status_code == 422, bad
    assert repo.saved == []
    assert c.put(URL, json={**GOOD, "enabled": False, "phone": None}, headers=auth("a_owner")).status_code == 200, "off needs no number"
    repo.own_line = True
    got = c.put(URL, json=GOOD, headers=auth("a_owner"))
    assert got.status_code == 409 and got.json()["error"]["code"] == "own_line"
    repo.own_line, repo.others_line = False, True
    got = c.put(URL, json=GOOD, headers=auth("a_owner"))
    assert got.status_code == 409 and got.json()["error"]["code"] == "number_not_possible"
    assert not any(word in got.text.lower() for word in ("assistant", "stack19", "shop", "another business", "in use")), "it does not say whose number it is"


def test_the_switch_is_off_by_default() -> None:
    from app.config import Settings

    assert Settings().call_hand_over is False
