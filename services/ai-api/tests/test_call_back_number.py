"""1 Dec 2026: the caller's number is kept ONLY when an incoming call raised a to-do somebody must call back (docs/contracts/caller-number.md); never otherwise, never for a do-not-call, never from a hidden number, never in
a log. The database side is pgTAP 314."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.telephony import persona
from app.telephony.call_back_number import NO_NUMBER_HANDOVER, NumberKeeper, owes_a_call_back
from app.telephony.call_session import CallPlan
from tests.test_dv_browser_voice import arun
from tests.test_ph_call import CALL, TENANT, Call, parts_for

NUMBER = "+919876543210"


class NumberStore:
    """What the call's database side would receive; remembers it."""

    def __init__(self, fails: bool = False) -> None:
        self.kept: list[tuple[uuid.UUID, str, dict[str, Any] | None]] = []
        self.cleared: list[uuid.UUID] = []
        self.fails = fails

    def keep_call_back_number(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, Any] | None = None) -> bool:
        if self.fails:
            raise RuntimeError(f"database down for {phone}")
        self.kept.append((call_id, phone, keys))
        return True

    def clear_call_back_number(self, tenant_id: uuid.UUID, call_id: uuid.UUID) -> None:
        self.cleared.append(call_id)


def inbound_plan(number: str | None = NUMBER, **kw: Any) -> CallPlan:
    return CallPlan(call_id=CALL, tenant_id=TENANT, direction="inbound", language="en", business="Sri Textiles", max_call_s=60, caller_number=number, caller_hidden=number is None, **kw)


# ---- the rule: what is a to-do --------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("captured,handover,dnc,owed", [
    ({}, False, False, False),
    ({}, True, False, True),
    ({"follow_up": "question"}, False, False, True),
    ({"follow_up": "asked_to_be_called"}, False, False, True),
    ({"follow_up": ""}, False, False, False),
    ({"visit_at": "2026-12-05T11:00:00+05:30"}, False, False, True),
    ({"visit_day": "Saturday"}, False, False, True),
    ({"visit_time": "evening, after 5"}, False, False, True),
    ({"visit_day": "  ", "visit_time": ""}, False, False, False),
    ({"visit_day": "Saturday"}, False, True, False),
    ({"follow_up": "question"}, True, True, False),
    ({}, True, True, False),
    (None, False, False, False),
])
def test_what_counts_as_a_call_back_to_do(captured: dict[str, Any] | None, handover: bool, dnc: bool, owed: bool) -> None:
    assert owes_a_call_back(captured, handover=handover, do_not_call=dnc) is owed


def test_the_number_never_shows_in_the_plan_a_log_or_the_keepers_failure(caplog: pytest.LogCaptureFixture) -> None:
    plan = inbound_plan()
    assert NUMBER not in repr(plan) and NUMBER[3:] not in repr(plan)
    store = NumberStore(fails=True)
    with caplog.at_level(logging.INFO):
        assert NumberKeeper(store, TENANT, NUMBER).keep(CALL) is False
        NumberKeeper(NumberStore(), TENANT, NUMBER).keep(CALL)
        NumberKeeper(NumberStore(), TENANT, None).keep(CALL)
    assert NUMBER[4:] not in caplog.text and "9876543210" not in caplog.text, "no digit of the number in any log line"
    assert "call_back_number kept=" in caplog.text


def test_a_number_that_could_not_be_kept_is_tried_once_more() -> None:
    class Once(NumberStore):
        def __init__(self, failures: int) -> None:
            super().__init__()
            self.tries, self.failures = 0, failures

        def keep_call_back_number(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, Any] | None = None) -> bool:
            self.tries += 1
            self.fails = self.tries <= self.failures
            return super().keep_call_back_number(tenant_id, call_id, phone, keys)

    for failures, kept, tries in ((0, True, 1), (1, True, 2), (2, False, 2)):
        store = Once(failures)
        assert NumberKeeper(store, TENANT, NUMBER).keep(CALL) is kept and store.tries == tries and len(store.kept) == int(kept)


def test_a_hidden_number_keeps_nothing_and_a_known_one_is_kept_once() -> None:
    store = NumberStore()
    assert NumberKeeper(store, TENANT, None).known is False and NumberKeeper(store, TENANT, None).keep(CALL) is False and not store.kept
    keeper = NumberKeeper(store, TENANT, NUMBER, keys=lambda n: {"version": 1, "phone": "ab" * 32})
    assert keeper.known and keeper.keep(CALL) is True and store.kept == [(CALL, NUMBER, {"version": 1, "phone": "ab" * 32})]


# ---- through a whole call -------------------------------------------------------------------------------------------------------------------------
@arun
async def test_a_caller_who_asks_for_a_person_has_the_number_kept() -> None:
    store = NumberStore()
    call = await Call(parts_for("hmm"), inbound_plan(), number_keeper=NumberKeeper(store, TENANT, NUMBER)).start()
    await call.after_opening()
    await call.sim.press("1")
    out = await call.result()
    assert out.handover and [(c, n) for c, n, _ in store.kept] == [(call.store.finished[0][0], NUMBER)] and not store.cleared
    assert persona.HANDOVER_ACK["en"] in [t["text"] for t in out.transcript], "the line that promises a call-back, because there IS a number"


@arun
async def test_a_call_that_raised_nothing_keeps_nothing() -> None:
    store = NumberStore()
    call = await Call(parts_for("what time do you open?"), inbound_plan(), number_keeper=NumberKeeper(store, TENANT, NUMBER)).start()
    await call.after_opening()
    await call.say()
    await call.sim.hang_up()
    await call.result()
    assert store.kept == [] and store.cleared == []


@arun
async def test_do_not_call_me_again_keeps_nothing_and_removes_what_was_kept() -> None:
    store = NumberStore()
    call = await Call(parts_for("please do not call me again"), inbound_plan(), number_keeper=NumberKeeper(store, TENANT, NUMBER)).start()
    await call.after_opening()
    await call.say()
    out = await call.result()
    assert out.do_not_call and store.kept == [] and len(store.cleared) == 1


@arun
async def test_a_hidden_number_gets_a_hand_over_line_that_promises_no_call_back() -> None:
    store = NumberStore()
    call = await Call(parts_for("hmm"), inbound_plan(None), number_keeper=NumberKeeper(store, TENANT, None)).start()
    await call.after_opening()
    await call.sim.press("1")
    out = await call.result()
    said = [t["text"] for t in out.transcript]
    assert out.handover and store.kept == []
    assert NO_NUMBER_HANDOVER["en"] in said and persona.HANDOVER_ACK["en"] not in said
    assert "call us again" in NO_NUMBER_HANDOVER["en"] and not re.search(r"will call you|call you back", NO_NUMBER_HANDOVER["en"])


def test_the_lines_without_a_number_promise_no_call_back_in_any_language() -> None:
    from app.telephony import promises

    assert set(NO_NUMBER_HANDOVER) == set(persona.HANDOVER_ACK)
    for language, line in NO_NUMBER_HANDOVER.items():
        assert not promises.follow_up_promised([line]) and promises.find(line) is None, (language, line)


# ---- nothing else reads the table -----------------------------------------------------------------------------------------------------------------
def test_only_the_named_files_know_the_table_or_its_functions() -> None:
    """No dialer, campaign, rule, WhatsApp send, webhook or model reads the caller's number: the application files that name the table or its functions are exactly these."""
    names = ("call_back_number", "call_back_numbers", "phone_call_back_number", "scheduler_purge_caller_numbers", "CallBackOut", "NumberPurge", "NumberKeeper")
    app = Path(__file__).resolve().parents[1] / "app"
    found = sorted(str(p.relative_to(app)) for p in app.rglob("*.py") if any(n in p.read_text(encoding="utf-8") for n in names))
    assert found == [
        "privacy/export_builder.py",   # the workspace export lists the table (the Owner reads the unexpired rows through the same row policy)
        "scheduler/worker.py", "telephony/call_back_number.py", "telephony/call_session.py", "telephony/housekeeping.py", "telephony/inbound_routes.py", "telephony/inbound_store.py",
        "telephony/models.py", "telephony/phone_llm.py",
        "telephony/refused_calls.py",   # writes only, through the NumberKeeper: a call refused because every line was busy (23 Dec 2026)
        "telephony/repository.py", "telephony/routes.py", "telephony/service.py", "today/models.py", "today/routes.py",
    ], found


# ---- the screens ----------------------------------------------------------------------------------------------------------------------------------
class NumbersRepo:
    """The calls repository of tests/test_ph_calls_api.py plus the function that reads the kept numbers."""

    def __init__(self, base: Any, rows: list[dict[str, Any]] | None = None, fails: bool = False) -> None:
        self._base, self.rows, self.fails = base, rows or [], fails

    def __getattr__(self, name: str) -> Any:
        return getattr(self._base, name)

    def call_back_numbers_for(self, token: str, tenant_id: uuid.UUID, call_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        if self.fails:
            raise RuntimeError("the database refused")
        return [r for r in self.rows if uuid.UUID(str(r["call_id"])) in call_ids]


def test_the_call_page_carries_the_number_for_the_roles_that_may_read_it_and_not_otherwise() -> None:
    from datetime import UTC, datetime

    from app.telephony.live import LiveCalls
    from app.telephony.service import CallsService
    from tests.fakes import TENANT_A, auth, make_client
    from tests.test_ph_calls_api import DONE_ID, NOW, FakeCallsRepo

    row = {"call_id": str(DONE_ID), "phone": NUMBER, "on_do_not_call": True, "expires_at": datetime(2026, 11, 17, tzinfo=UTC).isoformat()}
    repo = NumbersRepo(FakeCallsRepo(), [row])
    c, _ = make_client(calls=CallsService(repo, clock=lambda: NOW, takeover_allowed=True), live_calls=LiveCalls())
    url = f"/v1/tenants/{TENANT_A.id}/calls/{DONE_ID}"
    body = c.get(url, headers=auth("a_owner")).json()
    assert body["call_back"] == {"phone": NUMBER, "on_do_not_call": True, "expires_at": "2026-11-17T00:00:00Z", "why": None}
    assert "call_back" in c.get(url, headers=auth("a_sales")).json() and c.get(url, headers=auth("a_sales")).json()["call_back"]["phone"] == NUMBER
    listing = c.get(f"/v1/tenants/{TENANT_A.id}/calls", headers=auth("a_owner")).text
    assert NUMBER not in listing, "the list never carries the number"
    refusing = NumbersRepo(FakeCallsRepo(), [row], fails=True)
    c2, _ = make_client(calls=CallsService(refusing, clock=lambda: NOW, takeover_allowed=True), live_calls=LiveCalls())
    again = c2.get(url, headers=auth("a_owner"))
    assert again.status_code == 200 and again.json()["call_back"] is None, "a database that cannot answer is a page without the number, not a failed page"


def test_the_hourly_purge_runs_once_an_hour_and_never_fails_the_tick(caplog: pytest.LogCaptureFixture) -> None:
    from app.telephony.housekeeping import NumberPurge

    clock = {"t": 1000.0}
    seen: list[str] = []

    def call(token: str) -> dict[str, int]:
        seen.append(token)
        return {"call_back_numbers": 2, "missed_calls": 1}

    purge = NumberPurge(call, clock=lambda: clock["t"])
    assert purge.run("t") == {"call_back_numbers": 2, "missed_calls": 1} and purge.run("t") is None
    clock["t"] += NumberPurge.EVERY_S - 1
    assert purge.run("t") is None
    clock["t"] += 2
    assert purge.run("t") is not None and len(seen) == 2

    def boom(token: str) -> dict[str, int]:
        raise RuntimeError("down")

    failing = NumberPurge(boom, clock=lambda: clock["t"])
    with caplog.at_level(logging.INFO):
        assert failing.run("t") is None and failing.run("t") is None, "a failure is tried again on the next tick"
    assert "failed: RuntimeError" in caplog.text
