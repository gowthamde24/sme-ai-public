"""HUNG_UP_AUTO_CALL (25 Dec 2026): the one call back to a person who hung up. Each condition alone refuses; off, the gate decides exactly as before; no other kind of call can use the exception. Fakes only: nobody is dialled."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import uuid
from dataclasses import fields, replace
from datetime import datetime, timedelta
from itertools import product
from types import SimpleNamespace
from typing import Any, cast

import httpx
import pytest

from app.config import Settings
from app.outreach.wiring import build_return_calls_pass
from app.telephony import gate, persona, return_words
from app.telephony.inbound_routes import OutboundCall, _return_call_ended, build_call_parts
from app.telephony.outcome import CallOutcome
from app.telephony.plivo_api import FakePlivoApi, PlivoError
from app.telephony.plivo_outbound import (
    FactsUnread,
    OutboundRefused,
    PlivoOutbound,
    ReturnOf,
    StartNotFree,
    opening_for,
)
from app.telephony.return_calls import ReturnCallsStep
from app.telephony.service import CallsService
from app.telephony.settings import gate_settings
from app.telephony.voicelink_routes import _known_call
from tests.fakes import TENANT_A, auth, make_client
from tests.suppression_fakes import CLEAR
from tests.test_ph_calls_api import FakeCallsRepo
from tests.test_pl_inbound import BASE
from tests.test_pl_outbound import INDIA_10AM, TENANT, FakeRepo

PHONE = "+919000000011"
CALL, CONTACT = uuid.UUID(int=0xCA11), uuid.UUID(int=0xC0)
KEYS = ReturnOf({"version": 1, "phone": "a" * 64}, {})
LIVE = gate.Settings(mode="live", live_confirmed=True, outbound_real=True, outbound=True, return_calls=True)
HOURS = gate.Hours(days=range(1, 8), from_minute=0, to_minute=1440)
GOOD = gate.OutboundFacts(number=PHONE, purpose="return_call", now=INDIA_10AM, hours=HOURS, approval="return_call", approval_valid=True, allowed_purposes=("return_call",), can_contact=True, return_call_minutes=5,
                          own_number_verified=True, usage_ack=True, opening_line=return_words.opening("en", True))


# ------------------------------------------------------------------------------------------------------------------- the gate
def test_a_person_who_rang_within_two_hours_and_was_not_served_may_be_called_back() -> None:
    assert isinstance(gate.check_outbound(LIVE, GOOD), gate.Allowed)
    assert isinstance(gate.check_outbound(LIVE, replace(GOOD, return_call_minutes=120)), gate.Allowed)


@pytest.mark.parametrize(("change", "reason"), [
    ({"return_call_minutes": None}, "no_proof_of_request"), ({"return_call_minutes": 120.5}, "enquiry_too_old"), ({"return_call_minutes": -1}, "enquiry_too_old"),
    ({"approval": None}, "not_approved"), ({"approval_valid": False}, "not_approved"), ({"approval": "task"}, "no_proof_of_request"), ({"purpose": "sales_followup"}, "no_proof_of_request"),
    ({"billing_ok": False}, "billing_blocked"), ({"recent_complaints": 2}, "complaints_pause"), ({"logged_complaints": 5}, "complaints_pause"), ({"own_number_verified": False}, "no_own_number"),
    ({"usage_ack": False}, "usage_not_accepted"), ({"platform_paused": True}, "outbound_paused_by_staff"), ({"prospect": True}, "prospect_no_ai_call"), ({"calls_to_contact_this_week": 1}, "weekly_limit"),
    ({"suppressed": True}, "suppressed"), ({"can_contact": False}, "no_consent"), ({"erased_or_archived": True}, "erased_or_archived"), ({"dnd": "yes"}, "dnd"), ({"daily_cap": 3, "calls_today": 3}, "daily_cap"),
    ({"now": INDIA_10AM - timedelta(minutes=1)}, "outside_window"), ({"now": INDIA_10AM + timedelta(hours=11)}, "outside_window"), ({"active_calls_to_number": 1}, "already_calling"), ({"opening_line": "Hello"}, "no_ai_disclosure"),
])
def test_each_condition_alone_refuses(change: dict[str, Any], reason: str) -> None:
    got = gate.check_outbound(LIVE, replace(GOOD, **change))
    assert isinstance(got, gate.Refused) and got.reason == reason


@pytest.mark.parametrize(("change", "reason"), [({"return_calls": False}, "not_approved"), ({"outbound_real": False}, "outbound_not_real"), ({"live_confirmed": False}, "live_not_confirmed"), ({"outbound": False}, "telephony_off"), ({"mode": "off"}, "telephony_off")])
def test_each_platform_switch_alone_refuses(change: dict[str, Any], reason: str) -> None:
    got = gate.check_outbound(replace(LIVE, **change), GOOD)
    assert isinstance(got, gate.Refused) and got.reason == reason


def test_nothing_else_makes_such_a_call_neither_a_consent_id_nor_an_enquiry() -> None:
    for proof in ({"registered_consent": True}, {"enquiry_age_days": 1}, {"proof_of_request": True}, {"visit_age_days": 1}):
        got = gate.check_outbound(LIVE, replace(GOOD, return_call_minutes=None, **cast(Any, proof)))
        assert isinstance(got, gate.Refused) and got.reason == "no_proof_of_request"


def test_no_other_kind_of_call_can_use_the_exception() -> None:
    """Whatever carries the proof of a call back under another purpose or approval is refused, also when that call would have been allowed without it."""
    for purpose, approval in product((*sorted(gate.PROMOTIONAL | gate.TRANSACTIONAL), "return_call"), ("plan", "standing_rule", "task", "owner_test", "return_call")):
        if (purpose, approval) == ("return_call", "return_call"):
            continue
        f = replace(GOOD, purpose=purpose, approval=cast(Any, approval), allowed_purposes=(purpose,), proof_of_request=True, enquiry_age_days=1)
        got = gate.check_outbound(LIVE, f)
        assert isinstance(got, gate.Refused) and got.reason == "no_proof_of_request", (purpose, approval)


def test_a_phone_call_is_still_no_proof_for_any_other_call_and_the_switch_changes_nothing_for_them() -> None:
    """The same answers with the switch on and off, for every other purpose, and never an Allowed without a written request."""
    base = gate.OutboundFacts(number=PHONE, purpose="sales_followup", now=INDIA_10AM, hours=HOURS, approval="task", approval_valid=True, can_contact=True, own_number_verified=True, usage_ack=True, opening_line="the AI assistant of X")
    seen = set()
    for mode, purpose, age, proof, dnd, consent in product(("live", "sandbox"), sorted(gate.PROMOTIONAL | gate.TRANSACTIONAL), (None, 2, 8), (None, True, False), ("no", "unknown", "yes"), (True, False)):
        f = replace(base, purpose=purpose, enquiry_age_days=age, proof_of_request=proof, dnd=cast(Any, dnd), can_contact=consent)
        on = replace(LIVE, mode=cast(Any, mode), sandbox_numbers=frozenset({PHONE}))
        a, b = gate.check_outbound(on, f), gate.check_outbound(replace(on, return_calls=False), f)
        assert a == b
        if mode == "live" and age is None and proof is not True:
            assert a == gate.Refused("no_proof_of_request")
        seen.add(type(a))
    assert seen == {gate.Allowed, gate.Refused}
    assert {f.name: f.default for f in fields(gate.OutboundFacts)}["return_call_minutes"] is None and gate.Settings().return_calls is False


def test_it_needs_both_platform_switches() -> None:
    def made(**kw: Any) -> bool:
        return gate_settings(Settings(_env_file=None, telephony_mode="live", **kw)).return_calls  # type: ignore[call-arg]

    assert not made() and not made(hung_up_auto_call=True) and not made(hung_up_call_back=True) and made(hung_up_auto_call=True, hung_up_call_back=True)


# ------------------------------------------------------------------------------------------------------------------- the placer
class Repo(FakeRepo):
    def __init__(self) -> None:
        super().__init__()
        self.over: dict[str, Any] = {}
        self.mine = True
        self.proofs: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.broken = False

    def return_call_facts(self, token: str, tenant_id: uuid.UUID, incoming: uuid.UUID, number: str, keys: dict[str, Any], also: dict[str, Any]) -> dict[str, Any]:
        assert incoming == CALL and number == PHONE and keys == KEYS.keys
        if self.broken:
            raise RuntimeError("down")
        return {"approved": True, "return_call_minutes": 5, "can_contact": True, "suppressed": False, "erased_or_archived": False, "proof": False, "own_number_verified": True, "usage_ack": True, "platform_paused": False,
                "weekly_calls": 0, "weekly_limit": 1, "daily_cap": 20, "calls_today": 0, "hours": None, **self.over}

    def return_call_dialled(self, token: str, tenant_id: uuid.UUID, incoming: uuid.UUID, call_id: uuid.UUID) -> bool:
        assert self.rows[call_id]["state"] == "queued", "the proof is written before anything is dialled"
        self.proofs.append((incoming, call_id))
        return self.mine


def placer(repo: Repo, *, now: datetime = INDIA_10AM, **settings: Any) -> tuple[PlivoOutbound, FakePlivoApi]:
    api = FakePlivoApi()
    return PlivoOutbound(api=api, repo=repo, gate_settings=replace(LIVE, **settings), public_base=BASE, clock=lambda: now, provider="voicelink", do_not_contact=CLEAR), api


def back(out: PlivoOutbound, **kw: Any) -> Any:
    return out.place("tok", TENANT, PHONE, **cast(Any, {"approval_kind": "return_call", "approval_ref": CALL, "purpose": "return_call", "kind": "return", "language": "te", "business": "Ravi Textiles", "returning": KEYS, **kw}))


def test_the_call_is_placed_with_the_incoming_call_as_its_proof_and_never_with_a_written_request() -> None:
    repo = Repo()
    out, api = placer(repo)
    placed = back(out, contact_id=CONTACT)
    row = repo.rows[placed.call_id]
    assert row["state"] == "ringing" and row["purpose"] == "return_call" and row["link"] == {"contact_id": CONTACT, "sandbox": False} and row["ai_disclosed"] is True
    assert repo.proofs == [(CALL, placed.call_id)] and repo.proof_kept == [] and repo.facts_asked == [] and repo.approvals_asked == []
    assert len(api.placed) == 1


@pytest.mark.parametrize(("over", "reason"), [({"approved": False}, "not_approved"), ({"return_call_minutes": None}, "no_proof_of_request"), ({"return_call_minutes": 121}, "enquiry_too_old"), ({"weekly_calls": 1}, "weekly_limit"), ({"suppressed": True}, "suppressed"),
                                               ({"can_contact": False}, "no_consent"), ({"own_number_verified": False}, "no_own_number"), ({"platform_paused": None}, "outbound_paused_by_staff"), ({"calls_today": 20}, "daily_cap")])
def test_what_the_database_says_alone_refuses_and_nothing_is_dialled(over: dict[str, Any], reason: str) -> None:
    for mode in ("live", "sandbox"):
        if mode == "sandbox" and reason in ("no_own_number", "outbound_paused_by_staff"):
            continue
        repo = Repo()
        repo.over = over
        out, api = placer(repo, mode=mode, sandbox_numbers=frozenset({PHONE}))
        with pytest.raises(OutboundRefused) as why:
            back(out)
        assert why.value.reason == reason and api.placed == [] and [r["state"] for r in repo.rows.values()] == ["refused"], mode


def test_off_or_at_night_or_without_the_persons_keys_or_when_unread_or_no_longer_ours_nobody_is_dialled() -> None:
    for kw, settings, now, reason in (({}, {"return_calls": False}, INDIA_10AM, "not_approved"), ({}, {}, INDIA_10AM - timedelta(hours=2), "outside_window"), ({"returning": None}, {}, INDIA_10AM, "not_approved")):
        out, api = placer(Repo(), now=now, **cast(Any, settings))
        with pytest.raises(OutboundRefused) as why:
            back(out, **cast(Any, kw))
        assert why.value.reason == reason and api.placed == []
    repo = Repo()
    repo.broken = True
    out, api = placer(repo)
    with pytest.raises(FactsUnread):
        back(out)
    assert repo.rows == {} and api.placed == []
    repo = Repo()
    repo.mine = False
    out, api = placer(repo)
    with pytest.raises(OutboundRefused):
        back(out)
    assert api.placed == [] and [r["state"] for r in repo.rows.values()] == ["refused"]


# ------------------------------------------------------------------------------------------------------------------- the worker's step
class Rpc:
    def __init__(self, take: dict[str, Any], n: int = 1) -> None:
        self.take, self.n, self.asked = take, n, []   # type: ignore[var-annotated]

    def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
        self.asked.append((name, args))
        return [{"tenant_id": str(TENANT), "call_id": str(CALL), "phone": PHONE, "business": "Ravi Textiles", "language": "kn"}] * self.n if name == "return_call_due" else None

    def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.asked.append((name, args))
        return self.take


class Placer:
    def __init__(self, exc: Exception | None = None) -> None:
        self.exc, self.calls = exc, []   # type: ignore[var-annotated]

    def place(self, *args: Any, **kw: Any) -> None:
        self.calls.append((args, kw))
        if self.exc is not None:
            raise self.exc


KEY_RING = SimpleNamespace(keys_of=lambda email, phone: ({"version": 1, "phone": "a" * 64}, {}))


def run_step(rpc: Rpc, out: Placer, **kw: Any) -> Any:
    return ReturnCallsStep(cast(Any, rpc), out, KEY_RING, **kw).step("tok")


def test_the_step_takes_one_person_before_it_calls_and_says_who_they_are_to_the_gate() -> None:
    rpc, out = Rpc({"taken": True, "contact_id": str(CONTACT)}), Placer()
    done = run_step(rpc, out, say_ai_for=lambda token, tenant, job: job != "answer_calls")
    (args, kw), = out.calls
    assert args == ("tok", TENANT, PHONE) and kw["approval_kind"] == "return_call" and kw["purpose"] == "return_call" and kw["kind"] == "return" and kw["approval_ref"] == CALL and kw["contact_id"] == CONTACT
    assert kw["language"] == "kn" and kw["say_ai"] is False and kw["returning"].keys["phone"] == "a" * 64 and "goal" not in kw
    assert [n for n, _ in rpc.asked] == ["return_call_due", "return_call_take"] and done.started == 1


@pytest.mark.parametrize(("exc", "ended"), [(StartNotFree(), None), (OutboundRefused("outside_window"), "outside_window"), (PlivoError("rejected"), "failed")])
def test_a_refused_person_is_closed_with_the_word_and_only_an_undecided_one_may_be_taken_again(exc: Exception, ended: str | None) -> None:
    rpc = Rpc({"taken": True})
    run_step(rpc, Placer(exc))
    assert rpc.asked[-1] == ("return_call_end", {"p_tenant_id": str(TENANT), "p_call_id": str(CALL), "p_reason": ended})


def test_a_person_who_may_not_be_taken_or_is_one_of_the_shops_own_phones_is_not_called() -> None:
    out = Placer()
    assert run_step(Rpc({"taken": False, "why": "second_hang_up"}), out).refused == 1
    rpc = Rpc({"taken": True})
    assert run_step(rpc, out, shop_numbers={PHONE}).refused == 1 and rpc.asked[-1][1]["p_reason"] == "no_consent"
    out.exc = ValueError("x")
    rpc = Rpc({"taken": True})
    assert run_step(rpc, out).failed == 1 and rpc.asked[-1][0] == "return_call_take", "after a surprise they stay taken: nobody is rung twice"
    assert len(out.calls) == 1


# ------------------------------------------------------------------------------------------------------------------- the call itself
def test_it_says_who_calls_and_that_they_had_called_and_never_offers_anything() -> None:
    for language in ("en", "te", "hi", "kn", "ta", "ml", "mr"):
        on, off = opening_for("return", language), opening_for("return", language, say_ai=False)
        assert on is not None and off is not None and "{business}" in on and "{business}" in off and gate.has_ai_disclosure(on) and not gate.has_ai_disclosure(off)
    assert not any(ch.isascii() and ch.isalpha() for ch in cast(str, opening_for("return", "kn")).replace("{business}", "")), "Kannada letters for every word"
    prompt = persona.system_prompt(business="Ravi Textiles", assistant=None, language="en", purpose="return_call", facts=[], customer_first_name=None)
    assert "never offer, advertise or recommend" in prompt and "a price only when they ask" in prompt and "the only call back they get" in prompt and "this call came IN" not in prompt and "not to call again" in prompt


def test_our_bot_answers_such_a_call_only_as_a_whole_and_only_with_the_switch_on() -> None:
    def ok(purpose: str, kind: str, on: bool = True) -> bool:
        return _known_call(cast(Any, SimpleNamespace(gate_settings=replace(LIVE, return_calls=on))), purpose, kind)

    assert ok("return_call", "return") and not ok("return_call", "return", on=False)
    assert not ok("return_call", "task") and not ok("return_call", "goal") and not ok("visit_reminder", "return") and ok("visit_reminder", "test", on=False) and not ok("other", "task")


def test_the_assistant_has_the_approved_facts_on_a_call_back_and_not_on_another_placed_call(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    monkeypatch.setattr("app.telephony.inbound_routes.phone_parts", lambda *a, **kw: seen.append(kw["pack"]))
    inputs = SimpleNamespace(slots=[], pack_raw={}, stored=None, training=None, employee=None, monitored=False, assistant=None, corrections=[], main_prices_off=False)
    for kind in ("return", "task"):
        call = OutboundCall(row_id=CALL, language="en", purpose="return_call", kind=kind)
        build_call_parts(cast(Any, SimpleNamespace(llm_choice=("haiku", 1.0), first_token_s=1.0, recording_notice=False)), None, "X", "en", cast(Any, inputs), call)
    assert seen[0] is not None and seen[1] is None


@pytest.mark.parametrize(("result", "closes"), [
    (CallOutcome("completed", "goodbye", transcript=[{"who": "assistant", "text": "hello"}, {"who": "caller", "text": "are you open"}, {"who": "assistant", "text": "yes"}]), True),
    (CallOutcome("completed", "goodbye", do_not_call=True, transcript=[{"who": "caller", "text": "please don't call"}]), True),
    (CallOutcome("completed", "caller_hung_up", transcript=[{"who": "assistant", "text": "hello"}]), False),
    (CallOutcome("completed", "handover", handover=True, transcript=[{"who": "caller", "text": "a person"}, {"who": "assistant", "text": "ok"}]), False),
])
def test_the_entry_goes_when_they_were_helped_or_said_stop_and_stays_otherwise(result: CallOutcome, closes: bool) -> None:
    closed: list[Any] = []
    service = SimpleNamespace(store=SimpleNamespace(close_hung_up=lambda tenant, number: closed.append((tenant, number))))
    asyncio.run(_return_call_ended(cast(Any, service), TENANT, SimpleNamespace(from_number=PHONE), result))
    assert closed == ([(TENANT, PHONE)] if closes else [])


# ------------------------------------------------------------------------------------------------------------------- the Owner's switch, the worker's door
URL = f"/v1/tenants/{TENANT_A.id}/calls/return-call"


class SettingRepo(FakeCallsRepo):
    def __init__(self) -> None:
        super().__init__()
        self.saved: list[bool] = []

    def return_call_get(self, token: str, tenant_id: Any) -> dict[str, Any]:
        return {"enabled": False, "updated_at": None}

    def return_call_set(self, token: str, tenant_id: Any, enabled: bool) -> dict[str, Any]:
        self.saved.append(enabled)
        return {"enabled": enabled, "updated_at": "2026-12-25T10:00:00+00:00"}


def test_only_the_owner_turns_it_on_it_is_off_by_default_and_off_in_a_deployment_without_it() -> None:
    repo = SettingRepo()
    c, _ = make_client(calls=CallsService(repo, return_calls_on=True))
    assert c.get(URL, headers=auth("a_admin")).json() == {"available": True, "enabled": False, "updated_at": None}
    assert c.get(URL, headers=auth("a_sales")).status_code == 403
    for who in ("a_admin", "a_sales", "a_viewer"):
        assert c.put(URL, json={"enabled": True}, headers=auth(who)).status_code == 403, who
    assert repo.saved == [] and c.put(URL, json={"enabled": "yes"}, headers=auth("a_owner")).status_code == 422
    assert c.put(URL, json={"enabled": True}, headers=auth("a_owner")).json()["enabled"] is True and repo.saved == [True]
    off, _ = make_client(calls=CallsService(repo))
    assert off.get(URL, headers=auth("a_owner")).json()["available"] is False and off.put(URL, json={"enabled": True}, headers=auth("a_owner")).status_code == 409 and repo.saved == [True]


def test_the_worker_asks_only_with_both_switches_on_and_the_door_is_closed_while_it_is_off() -> None:
    on = {"hung_up_auto_call": True, "hung_up_call_back": True, "outreach_dialer": "voicelink", "outreach_api_url": "https://api.example.com", "public_base_url": "https://api.example.com"}
    assert build_return_calls_pass(Settings(_env_file=None, **{**on, "hung_up_auto_call": False})) is None  # type: ignore[call-arg, arg-type]
    assert build_return_calls_pass(Settings(_env_file=None, **{**on, "hung_up_call_back": False})) is None  # type: ignore[call-arg, arg-type]
    made = build_return_calls_pass(Settings(_env_file=None, **on))  # type: ignore[call-arg, arg-type]
    seen: list[httpx.Request] = []

    def closed(r: httpx.Request) -> httpx.Response:
        seen.append(r)
        return httpx.Response(404)

    made._client = httpx.Client(transport=httpx.MockTransport(closed))
    assert made.run("tok") is None and str(seen[0].url) == "https://api.example.com/v1/internal/telephony/return-calls"
    c, _ = make_client()
    assert c.post("/v1/internal/telephony/return-calls", json={"limit": 1}, headers=auth("a_owner")).status_code == 404


