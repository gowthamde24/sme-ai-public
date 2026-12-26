"""Every line is busy and one more call comes in (23 Dec 2026): the shop gets a missed call, the team gets an alarm, the refusal and the live calls are not touched. The real route with a simulated VoiceLink; the numbers are test numbers."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import functools
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.billing.mail import FakeEmailSender
from app.browser_voice.limits import Limits
from app.config import ConfigurationError, Settings
from app.telephony import gate
from app.telephony.inbound_routes import InboundService
from app.telephony.live import LiveCalls
from app.telephony.outcome import CallOutcome
from app.telephony.refused_calls import CapacityAlarm, MissedCalls, RefusedCall
from app.telephony.simulator import QueueWire, SimulatedVoicelink
from app.telephony.voicelink_routes import VoicelinkConfig, handle
from app.telephony.wiring import build_phone_inbound
from tests.test_dv_browser_voice import until
from tests.test_ph_inbound import fake_parts

TOKEN = "voicelink-bot-address-token-for-tests-0123456789abcdef"
CALLER = "+919000000998"
LINE = "+918065590140"
SHOP = "+919000000111"
TENANT = uuid.UUID(int=0x0B0E)
LINE_ID = uuid.UUID(int=0x11E)


def arun(test: Callable[..., Any]) -> Callable[..., None]:
    """Runs an async test, fixtures included."""

    @functools.wraps(test)
    def run(*args: Any, **kwargs: Any) -> None:
        asyncio.run(test(*args, **kwargs))

    return run


class Store:
    """The database side: what was written, in order, and what was asked to fail."""

    def __init__(self, *, begin_fails: int = 0, finish_fails: int = 0, number_fails: bool = False, slow: threading.Event | None = None, lines: int | None = None) -> None:
        self.row = {"tenant_id": str(TENANT), "line_id": str(LINE_ID), "inbound_on": True, "provider": "voicelink", "business": "Test Shop", **({"lines": lines} if lines is not None else {})}
        self.begin_fails, self.finish_fails, self.number_fails, self.slow = begin_fails, finish_fails, number_fails, slow
        self.begun: list[tuple[uuid.UUID, uuid.UUID, str, bool]] = []
        self.finished: list[tuple[uuid.UUID, CallOutcome, float]] = []
        self.progress: list[uuid.UUID] = []
        self.notes: list[tuple[uuid.UUID, Any, Any]] = []
        self.numbers: list[tuple[uuid.UUID, uuid.UUID, str, Any]] = []
        self.threads: set[str] = set()

    def line_find(self, number: str) -> dict[str, Any] | None:
        return dict(self.row) if number == LINE else None

    def begin(self, tenant: uuid.UUID, language: str, provider: str = "exotel", refuse_reason: str | None = None, ai_disclosed: bool = True) -> uuid.UUID:
        assert refuse_reason is None, "a row with a refuse reason is 'refused': it is not in the Missed list and sends no call.missed"
        self.threads.add(threading.current_thread().name)
        if self.slow is not None:
            self.slow.wait(10)
        if self.begin_fails:
            self.begin_fails -= 1
            raise RuntimeError(f"no row for {CALLER}")
        call = uuid.uuid4()
        self.begun.append((call, tenant, provider, ai_disclosed))
        return call

    def keep_call_back_number(self, tenant: uuid.UUID, call: uuid.UUID, phone: str, keys: dict[str, object] | None = None) -> bool:
        if self.number_fails:
            raise RuntimeError(f"cannot keep {phone}")
        self.numbers.append((tenant, call, phone, keys))
        return True

    def for_call(self, tenant: uuid.UUID) -> Any:
        store = self

        class Row:
            def mark_in_progress(self, call: uuid.UUID, sid: str | None) -> None:
                store.progress.append(call)

            def finish(self, call: uuid.UUID, outcome: CallOutcome, duration_s: float) -> None:
                if store.finish_fails:
                    store.finish_fails -= 1
                    raise RuntimeError(f"cannot close the call of {CALLER}")
                store.finished.append((call, outcome, duration_s))

            def note(self, call: uuid.UUID, assistant: str | None, line_id: str | None) -> None:
                store.notes.append((call, assistant, line_id))

            def heartbeat(self, call: uuid.UUID) -> None: ...

            def state(self, call: uuid.UUID) -> str | None:
                return next((o.state for c, o, _ in store.finished if c == call), "queued")

        return Row()

    def missed(self) -> list[CallOutcome]:
        return [o for _, o, _ in self.finished if o.state == "busy"]


class Charger:
    def __init__(self) -> None:
        self.charged: list[Any] = []

    def charge(self, *args: Any) -> None:
        self.charged.append(args)


class Ring:
    """The keyed scramble of the do-not-call list (app/suppression/keys.py), as the call code asks for it."""

    def keys_of(self, email: str | None, phone: str) -> tuple[dict[str, Any], Any]:
        return {"phone": "k1:" + "a" * 64}, None


def service(store: Store, *, limit: int = 2, **kw: Any) -> InboundService:
    return InboundService(secret=b"", public_base="https://api.example.test", gate_settings=gate.Settings(mode="live", live_confirmed=True, sandbox_numbers=frozenset(), shop_numbers=frozenset({SHOP}), max_concurrent=limit, outbound=False),
                          store=cast(Any, store), calls=None, cost_paise_per_minute=100, language="en", business="Test Shop", max_call_s=20, parts_for=fake_parts, voicelink=VoicelinkConfig(ws_token=TOKEN),
                          **{"missed": MissedCalls(sleep=lambda s: None), **kw})


async def ring(svc: InboundService, live: Any, call_id: str, *, caller: str = CALLER, pace: float = 0) -> tuple[SimulatedVoicelink, asyncio.Task[None]]:
    ours, theirs = QueueWire.pair()
    sim = SimulatedVoicelink(theirs, pace=pace, call_id=call_id, stream_id=f"st-{call_id}", caller=caller, to=LINE)
    task = asyncio.ensure_future(handle(svc, SimpleNamespace(limits=Limits()), live, TOKEN, ours, open_timeout=2.0))
    await sim.connect()
    return sim, task


class Full:
    """A live count that is at the limit."""

    def __init__(self, n: int = 2, here: int = 0) -> None:
        self.n, self.here = n, here

    def count(self) -> int:
        return self.n

    def count_for_tenant(self, tenant: uuid.UUID) -> int:
        return self.here


@pytest.fixture
def logs() -> Iterator[list[str]]:
    records: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())  # type: ignore[method-assign]
    logger = logging.getLogger("app.telephony")
    before = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield records
    logger.removeHandler(handler)
    logger.setLevel(before)


def no_number(records: list[str]) -> bool:
    text = " ".join(records)
    return not any(n[3:] in text for n in (CALLER, LINE, SHOP)) and TOKEN not in text


# ---------------------------------------------------------------------------------------------------------------- the missed call
@arun
async def test_two_calls_are_live_and_the_third_is_a_missed_call_and_the_two_go_on() -> None:
    store, live, charger = Store(), LiveCalls(), Charger()
    svc = service(store, key_ring=Ring(), charge=charger)
    first, t1 = await ring(svc, live, "call-one")
    second, t2 = await ring(svc, live, "call-two")
    await until(lambda: live.count() == 2 and bool(first.heard.marks) and bool(second.heard.marks), 8)
    third, t3 = await ring(svc, live, "call-three")
    await asyncio.wait_for(t3, 5)
    await until(lambda: len(store.numbers) == 1, 5)
    assert third.heard.audio_bytes == 0 and live.count() == 2 and not t1.done() and not t2.done(), "refused as before, and the two live calls are still on"
    (row, outcome, seconds), = store.finished
    assert (outcome.state, outcome.end_reason, outcome.outcome) == ("busy", "busy", "no_answer") and outcome.captured == {"caller_ending": "998"}
    assert seconds == 0 and outcome.cost_paise == 0 and charger.charged == [] and row not in store.progress, "never answered, no seconds, no cost: nothing to bill"
    assert [b for b in store.begun if b[0] == row] == [(row, TENANT, "voicelink", False)]
    assert store.numbers == [(TENANT, row, CALLER, {"phone": "k1:" + "a" * 64})], "the number, with the scramble that lets the row say it is on the do-not-call list (a STOP), exactly as for any call-back"
    assert (row, None, str(LINE_ID)) in store.notes
    for sim, task in ((first, t1), (second, t2)):
        await sim.hang_up()
        await asyncio.wait_for(task, 10)
    assert len(store.finished) == 3 and len(store.missed()) == 1 and len(store.numbers) == 1


@arun
async def test_the_provider_asks_again_for_the_same_call_and_it_is_one_missed_call_but_another_call_is_another() -> None:
    store = Store()
    svc = service(store)
    for call in ("same-call", "same-call", "same-call", "other-call"):
        _, task = await ring(svc, Full(), call)
        await asyncio.wait_for(task, 5)
    await until(lambda: len(store.numbers) == 2, 5)
    await asyncio.sleep(0.1)
    assert len(store.begun) == 2 and len(store.missed()) == 2


@arun
async def test_a_call_that_was_answered_is_not_missed_when_its_stream_comes_back_to_full_lines() -> None:
    store, live = Store(), LiveCalls()
    svc = service(store)
    sim, task = await ring(svc, live, "answered")
    await until(lambda: bool(sim.heard.marks), 8)
    _, again = await ring(svc, Full(), "answered")
    await asyncio.wait_for(again, 5)
    await asyncio.sleep(0.1)
    assert len(store.begun) == 1 and store.missed() == []
    await sim.hang_up()
    await asyncio.wait_for(task, 10)


@arun
async def test_a_slow_database_delays_neither_the_refusal_nor_the_shared_threads() -> None:
    stuck = threading.Event()
    store = Store(slow=stuck)
    svc = service(store)
    began = time.monotonic()
    calls = [await ring(svc, Full(), f"call-{i}") for i in range(6)]
    await asyncio.wait_for(asyncio.gather(*(t for _, t in calls)), 5)
    assert time.monotonic() - began < 3 and store.begun == [], "all refused while nothing could be written"
    assert await asyncio.wait_for(asyncio.to_thread(lambda: "free"), 1) == "free"
    stuck.set()
    await until(lambda: len(store.missed()) == 6, 5)
    assert all(name.startswith("missed-call") for name in store.threads), "never the threads the live calls use"


@arun
async def test_a_failed_write_is_logged_without_the_number_and_a_retry_of_the_call_is_then_written(logs: list[str]) -> None:
    store = Store(begin_fails=1)
    svc = service(store)
    sim, task = await ring(svc, Full(), "call-x")
    await asyncio.wait_for(task, 5)
    await until(lambda: any("missed_call not_recorded why=RuntimeError" in r for r in logs), 5)
    assert sim.heard.audio_bytes == 0 and any("voicelink_inbound refused=too_many_calls" in r for r in logs) and no_number(logs)
    await until(lambda: svc.missed is not None and svc.missed._waiting == 0, 5)
    _, task = await ring(svc, Full(), "call-x")
    await asyncio.wait_for(task, 5)
    await until(lambda: len(store.numbers) == 1, 5)
    assert len(store.missed()) == 1 and no_number(logs)


@arun
async def test_a_row_that_does_not_close_is_tried_again_and_is_never_written_twice(logs: list[str]) -> None:
    store = Store(finish_fails=2)
    svc = service(store)
    _, task = await ring(svc, Full(), "call-y")
    await asyncio.wait_for(task, 5)
    await until(lambda: len(store.numbers) == 1, 5)
    assert len(store.begun) == 1 and len(store.missed()) == 1
    never = Store(finish_fails=99, number_fails=True)
    svc = service(never)
    for _ in range(2):
        _, task = await ring(svc, Full(), "call-z")
        await asyncio.wait_for(task, 5)
    await until(lambda: any("call_back_number kept=no why=RuntimeError" in r for r in logs), 5)
    assert len(never.begun) == 1 and any("missed_call finish_failed" in r and "why=RuntimeError" in r for r in logs) and no_number(logs)


@arun
async def test_by_default_nothing_about_a_refused_caller_is_written_and_the_team_is_still_told(logs: list[str]) -> None:
    store, mail = Store(), FakeEmailSender()
    svc = service(store, missed=None, capacity=alarm(mail))
    sim, task = await ring(svc, Full(), "call-off")
    await asyncio.wait_for(task, 5)
    await until(lambda: len(mail.sent) == 1, 5)
    assert store.begun == [] and store.numbers == [] and store.notes == [] and sim.heard.audio_bytes == 0
    assert "The business is not told" in mail.sent[0].body and "Missed list" not in mail.sent[0].body
    text = " ".join(logs)
    assert "voicelink_inbound refused=too_many_calls" in text and "missed_call" not in text, "the refusal is in the log, and nothing was tried for the Missed list"
    assert no_number(logs) and not [w for w in (CALLER[-4:], "call-off", "Test Shop", str(TENANT), str(LINE_ID)) if w in text], "no line says who called, which call it was or whom they called"


def refused_call(key: str = "k") -> RefusedCall:
    return RefusedCall(key=key, line=LINE, provider="voicelink", language="en", ending="998", hidden=False, keeper_for=lambda t: SimpleNamespace(keep_missed=lambda c: True))


@arun
async def test_a_row_that_did_not_close_is_closed_later_by_the_same_server() -> None:
    store, missed = Store(finish_fails=4), MissedCalls(sleep=lambda s: None, close_again_s=0.1)
    assert missed.record(store, refused_call())
    await until(lambda: len(store.missed()) == 1, 5)
    await until(lambda: missed._open == {}, 5)
    assert len(store.begun) == 1, "three tries at once, one a little later, the next one closed it"


def test_a_server_that_stops_closes_the_row_first_and_does_not_wait_for_the_pauses() -> None:
    store, missed = Store(finish_fails=3), MissedCalls()
    missed.record(store, refused_call())
    began = time.monotonic()
    missed.stop()
    assert len(store.missed()) == 1 and missed._open == {} and time.monotonic() - began < 2


def test_a_close_whose_answer_was_lost_is_not_tried_again() -> None:
    class Lost(Store):
        def for_call(self, tenant: uuid.UUID) -> Any:
            row = super().for_call(tenant)
            real = row.finish

            def finish(call: uuid.UUID, outcome: CallOutcome, duration_s: float) -> None:
                real(call, outcome, duration_s)
                raise TimeoutError

            row.finish = finish
            return row

    store, missed = Lost(), MissedCalls(sleep=lambda s: None)
    missed.record(store, refused_call())
    missed.stop()
    assert len(store.finished) == 1 and missed._open == {}


@arun
async def test_a_blocked_caller_is_not_a_missed_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gate asks about a blocked caller before it counts the lines, so such a call never becomes a missed call."""
    real = gate.InboundFacts
    monkeypatch.setattr(gate, "InboundFacts", lambda **kw: real(**{**kw, "blocked_caller": True}))
    store, mail = Store(), FakeEmailSender()
    svc = service(store, capacity=alarm(mail))
    _, task = await ring(svc, Full(), "call-b")
    await asyncio.wait_for(task, 5)
    await asyncio.sleep(0.1)
    assert store.begun == [] and store.numbers == [] and mail.sent == []


@arun
async def test_a_forward_that_hid_the_caller_is_missed_without_a_number() -> None:
    store = Store()
    _, task = await ring(service(store), Full(), "call-h", caller=SHOP)
    await asyncio.wait_for(task, 5)
    await until(lambda: len(store.notes) == 1, 5)
    outcome, = store.missed()
    assert "caller_ending" not in outcome.captured and set(outcome.captured) == {"caller_number"} and store.numbers == []


@arun
async def test_the_other_refusals_leave_nothing_as_before() -> None:
    for change in ({"inbound_on": False}, {"provider": "plivo"}, {"kyc_blocked": True}, {"wallet_inbound_blocked": True}):
        store = Store()
        store.row.update(change)
        _, task = await ring(service(store), Full(), "call-o")
        await asyncio.wait_for(task, 5)
        await asyncio.sleep(0.05)
        assert store.begun == [], change


def test_too_many_waiting_calls_are_dropped_and_said(logs: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.telephony.refused_calls.MAX_WAITING", 1)
    stuck = threading.Event()
    store, missed = Store(slow=stuck), MissedCalls()

    assert missed.record(store, refused_call("a")) and not missed.record(store, refused_call("b"))
    assert any("why=too_many_waiting" in r for r in logs)
    stuck.set()
    assert LINE not in repr(refused_call("a"))


# ---------------------------------------------------------------------------------------------------------------- the alarm
class Rpc:
    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        assert function == "ops_alert_recipients"
        return {"emails": ["owner@stack19.test"]}


def alarm(mail: Any, *, limit: int = 2, **kw: Any) -> CapacityAlarm:
    return CapacityAlarm(Rpc(), lambda: "tok", mail, limit, **kw)


@arun
async def test_the_team_is_told_when_the_calls_come_within_two_of_the_limit_once_an_hour() -> None:
    now, mail = [0.0], FakeEmailSender()
    a = alarm(mail, limit=5, clock=lambda: now[0])
    a.started(1)
    a.started(2)
    await asyncio.sleep(0.05)
    assert mail.sent == []
    for n in (3, 4, 5, 3):
        a.started(n)
    await until(lambda: len(mail.sent) == 1, 2)
    now[0] = 3599
    a.started(3)
    await asyncio.sleep(0.05)
    assert len(mail.sent) == 1 and mail.sent[0].subject == "[Stack19] Phone lines nearly full: 3 of 5"
    now[0] = 3601
    a.started(4)
    await until(lambda: len(mail.sent) == 2, 2)


@arun
async def test_with_a_limit_of_two_there_is_no_nearly_full_warning() -> None:
    mail = FakeEmailSender()
    for n in (1, 2):
        alarm(mail, limit=2).started(n)
    await asyncio.sleep(0.05)
    assert mail.sent == []


@arun
async def test_the_warning_starts_at_the_number_that_is_set() -> None:
    mail = FakeEmailSender()
    a = alarm(mail, limit=10, warn_at=7)
    a.started(6)
    await asyncio.sleep(0.05)
    assert mail.sent == []
    a.started(7)
    await until(lambda: len(mail.sent) == 1, 2)
    assert mail.sent[0].subject == "[Stack19] Phone lines nearly full: 7 of 10"


def test_the_warning_number_is_unset_by_default() -> None:
    from app.config import Settings

    assert Settings().capacity_warn_at is None and Settings(capacity_warn_at=7).capacity_warn_at == 7
    assert alarm(None, limit=10)._warn_at == 8 and alarm(None, limit=2)._warn_at is None


@arun
async def test_a_notice_about_room_goes_to_the_same_people() -> None:
    mail = FakeEmailSender()
    alarm(mail).notice("4 extra lines are sold", "counts only")
    await until(lambda: len(mail.sent) == 1, 2)
    assert mail.sent[0].to == "owner@stack19.test" and mail.sent[0].subject == "[Stack19] 4 extra lines are sold" and mail.sent[0].body == "counts only"


@arun
async def test_the_first_refused_call_is_told_at_once_and_the_next_ones_together_and_none_is_lost() -> None:
    mail = FakeEmailSender()
    a = alarm(mail, limit=2, refused_every_s=0.4)
    a.refused(platform=True)
    await until(lambda: len(mail.sent) == 1, 2)
    for _ in range(3):
        a.refused(platform=True)
    a.refused(platform=False)
    await asyncio.sleep(0.1)
    assert len(mail.sent) == 1, "quiet for a while"
    await until(lambda: len(mail.sent) == 2, 2)
    assert "4 calls refused" in mail.sent[1].subject and "3 calls refused because all 2 lines of the platform" in mail.sent[1].body and "1 call refused because all lines of that business" in mail.sent[1].body
    await asyncio.sleep(0.6)
    assert len(mail.sent) == 2, "nothing new, nothing told"
    assert len({m.idempotency_key for m in mail.sent}) == 2


@arun
async def test_refused_calls_stay_on_the_count_until_their_email_was_sent() -> None:
    class Flaky(FakeEmailSender):
        fails = 1

        def send(self, message: Any) -> bool:
            if self.fails:
                self.fails -= 1
                return False
            return super().send(message)

    mail = Flaky()
    a = alarm(mail, refused_every_s=5, tell_again_s=0.2)
    a.refused(platform=True)
    a.refused(platform=True)
    await until(lambda: len(mail.sent) == 1, 3)
    assert "2 calls refused" in mail.sent[0].subject
    await until(lambda: a._platform == 0, 2)
    await asyncio.sleep(0.3)
    assert len(mail.sent) == 1


@arun
async def test_a_nearly_full_warning_that_was_not_sent_is_tried_again() -> None:
    now, mail = [0.0], FakeEmailSender()
    real, a = mail.send, alarm(mail, limit=5, clock=lambda: now[0])
    mail.send = lambda message: False  # type: ignore[method-assign]
    a.started(3)
    await until(lambda: a._near_at != 0.0, 2)
    mail.send = real  # type: ignore[method-assign]
    now[0] = 301.0
    a.started(3)
    await until(lambda: len(mail.sent) == 1, 2)


@arun
async def test_the_route_raises_both_alarms_without_a_number_or_a_name(logs: list[str]) -> None:
    store, mail, live = Store(), FakeEmailSender(), LiveCalls()
    svc = service(store, limit=3, capacity=alarm(mail, limit=3))
    sim, task = await ring(svc, live, "call-1")
    await until(lambda: len(mail.sent) == 1, 5)
    assert "1 of 3" in mail.sent[0].subject
    _, refused = await ring(svc, Full(3), "call-2")
    await asyncio.wait_for(refused, 5)
    await until(lambda: len(mail.sent) == 2, 5)
    text = " ".join(m.subject + m.body for m in mail.sent)
    assert "all 3 lines of the platform" in text and "Test Shop" not in text and str(TENANT) not in text and no_number([text]) and no_number(logs)
    await sim.hang_up()
    await asyncio.wait_for(task, 10)


@arun
async def test_a_business_whose_own_lines_are_full_is_a_missed_call_and_told_as_its_own_lines() -> None:
    store, mail = Store(lines=1), FakeEmailSender()
    _, task = await ring(service(store, limit=8, capacity=alarm(mail, limit=8)), Full(1, here=1), "call-w")
    await asyncio.wait_for(task, 5)
    await until(lambda: len(store.missed()) == 1 and len(mail.sent) == 1, 5)
    assert "all lines of that business" in mail.sent[0].body and "platform" not in mail.sent[0].body


@arun
async def test_an_alarm_that_fails_leaves_the_refusal_and_the_missed_call_alone(logs: list[str]) -> None:
    class Down:
        name = "down"

        def send(self, message: Any) -> bool:
            raise RuntimeError(CALLER)

    store = Store()
    _, task = await ring(service(store, capacity=alarm(Down())), Full(), "call-d")
    await asyncio.wait_for(task, 5)
    await until(lambda: len(store.missed()) == 1 and any("call_capacity not_told why=RuntimeError" in r for r in logs), 5)
    assert no_number(logs)


# ---------------------------------------------------------------------------------------------------------------- the wiring
def settings(**kw: Any) -> Settings:
    return Settings(**{"telephony_mode": "sandbox", "voicelink_ws_token": TOKEN, "public_base_url": "https://api.example.test", "scheduler_email": "s@example.test", "scheduler_password": "x", "telephony_max_concurrent": 7, "billing_charge_calls": True,
                       "voicelink_username": "u", "voicelink_password": "p", "telephony_outbound": True, "telephony_provider": "voicelink", **kw})


def build(cfg: Settings, mail: Any = None) -> InboundService:
    built = build_phone_inbound(cfg, "https://db.example.test/rest/v1", "https://db.example.test", "anon", LiveCalls(), None, mail_sender=mail)
    assert built is not None
    return built


def test_the_deployment_gets_the_alarm_with_its_own_limit_and_real_providers_by_default() -> None:
    svc = build(settings(), FakeEmailSender())
    assert svc.capacity is not None and svc.capacity.limit == 7
    assert Settings().refused_calls_record is False and svc.missed is None, "nothing about a refused caller is written until the setting is on"
    assert build(settings(refused_calls_record=True)).missed is not None
    assert svc.parts_for is None and svc.backchannels and svc.call_summaries and svc.english_lines and svc.budget is not None and svc.usage is not None and svc.charge is not None and svc.outbound is not None


def test_the_load_test_switch_takes_every_provider_out_and_is_refused_in_live_mode() -> None:
    assert Settings().telephony_fake_providers is False
    svc = build(settings(telephony_fake_providers=True))
    assert svc.parts_for is not None
    assert not (svc.backchannels or svc.call_summaries or svc.english_lines) and svc.budget is None and svc.opening_store is None and svc.usage is None and svc.charge is None and svc.outbound is None
    with pytest.raises(ConfigurationError):
        build(settings(telephony_mode="live", telephony_live_confirmed=True, telephony_fake_providers=True))
