"""\"Call people\" by the worker (21 Dec 2026): the step, the person handed to the gate, the honest card, the refused approve, and that nothing is dialled from the owner's own request."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any, cast

import httpx
import pytest

from app.errors import ApiError
from app.outreach.wiring import build_task_calls_pass
from app.tasks.call_step import TaskCallsStep
from app.tasks.dialer import FakeDialer, NoDialer
from app.tasks.resolver import Person
from app.tasks.service import TasksService
from app.tasks.worker_calls import TaskCallsPass
from app.telephony import gate
from app.telephony.plivo_api import PlivoError
from app.telephony.plivo_outbound import OutboundRefused, PlivoOutbound
from app.telephony.plivo_tasks import EmployeeOffHours, PlivoTaskDialer
from app.telephony.wiring import build_named_dialer, build_tasks_dialer

T, TASK, ROW, LEAD, CONTACT = (uuid.UUID(int=n) for n in range(1, 6))
GOOD: dict[str, Any] = {"prospect": False, "proof": True, "proof_source": "website_form", "enquiry_age_days": 2, "weekly_calls": 0, "weekly_limit": 1, "suppressed": False, "complaints_10d": 0, "logged_complaints_10d": 0,
                        "own_number_verified": True, "usage_ack": True, "platform_paused": False, "can_contact": True, "daily_cap": 20}


def row(**kw: Any) -> dict[str, Any]:
    return {"tenant_id": str(T), "tenant_name": "Ravi Textiles", "task_id": str(TASK), "row_id": str(ROW), "contact_id": str(CONTACT), "lead_id": str(LEAD), "name": "Asha", "phone": "+91 90000 00011", "language": "te", "template": "custom",
            "goal": "Ask about the sarees", "questions": [], **kw}


class Rpc:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows, self.asked = rows, []   # type: ignore[var-annotated]

    def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.asked.append(name)
        return {"collected": 1}

    def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
        self.asked.append(name)
        return self.rows if name == "scheduler_task_calls_claim" else True


class Starts:
    def __init__(self, *what: Exception | None) -> None:
        self.what, self.rows = list(what), []   # type: ignore[var-annotated]

    def start(self, r: dict[str, Any], token: str) -> None:
        self.rows.append(r)
        exc = self.what.pop(0)
        if exc is not None:
            raise exc


def test_a_step_collects_first_then_claims_and_counts_every_ending() -> None:
    rpc = Rpc([row(), row(), row(), row(), row()])
    done = TaskCallsStep(cast(Any, rpc), Starts(None, OutboundRefused("no_proof_of_request"), EmployeeOffHours(), PlivoError("busy"), RuntimeError("x"))).step("tok")
    assert rpc.asked[:2] == ["scheduler_task_calls_collect", "scheduler_task_calls_claim"]
    assert (done.collected, done.started, done.refused, done.held, done.failed) == (1, 1, 1, 1, 2)
    assert rpc.asked.count("scheduler_task_call_release") == 1   # only the person whose employee is off duty is put back by hand


class Placer:
    def __init__(self) -> None:
        self.kw: dict[str, Any] = {}

    def place(self, token: str, tenant: uuid.UUID, phone: str, **kw: Any) -> Any:
        self.kw = kw
        return SimpleNamespace(call_id=uuid.uuid4())


def test_the_gate_is_told_who_the_person_is() -> None:
    placer = Placer()
    PlivoTaskDialer(placer, None).start(row(), "tok")   # type: ignore[arg-type]
    assert placer.kw["lead_id"] == LEAD and placer.kw["contact_id"] == CONTACT   # without the lead the gate has no facts and refuses every live call
    assert placer.kw["approval_kind"] == "task" and placer.kw["approval_ref"] == TASK and placer.kw["purpose"] == "sales_followup"


def outbound(**kw: Any) -> PlivoOutbound:
    out = PlivoOutbound.__new__(PlivoOutbound)
    out._gate = gate.Settings(**{"mode": "live", "live_confirmed": True, "outbound": True, "outbound_real": True, **kw})
    return out


@pytest.mark.parametrize(("change", "why"), [
    ({}, None), ({"proof": False, "enquiry_age_days": None}, "no_proof_of_request"), ({"enquiry_age_days": 8}, "enquiry_too_old"), ({"weekly_calls": 1}, "weekly_limit"),
    ({"prospect": True}, "prospect_no_ai_call"), ({"prospect": None}, "prospect_no_ai_call"), ({"suppressed": True}, "suppressed"), ({"proof_source": "purchase", "enquiry_age_days": None}, "no_proof_of_request")])
def test_the_card_uses_the_gates_rules_about_the_person(change: dict[str, Any], why: str | None) -> None:
    assert outbound().person_reason("sales_followup", {**GOOD, **change}) == why


@pytest.mark.parametrize(("settings", "change", "line", "why"), [
    ({}, {}, {}, None), ({"outbound_real": False}, {}, {}, "telephony_off"), ({"mode": "off"}, {}, {}, "telephony_off"), ({}, {"platform_paused": True}, {}, "outbound_paused_by_staff"), ({}, {"platform_paused": None}, {}, "outbound_paused_by_staff"),
    ({}, {"own_number_verified": False}, {}, "no_own_number"), ({}, {"usage_ack": False}, {}, "usage_not_accepted"), ({}, {}, {"billing_blocked": True}, "billing_blocked"), ({}, {"complaints_10d": 2}, {}, "complaints_pause"), ({}, {}, None, "no_own_number")])
def test_why_a_workspace_cannot_call(settings: dict[str, Any], change: dict[str, Any], line: dict[str, Any] | None, why: str | None) -> None:
    out = outbound(**settings)
    out._repo = SimpleNamespace(line_for_tenant=lambda *_: line, facts=lambda *_: {**GOOD, **change})
    assert out.workspace_reason("tok", T) == why


def test_the_card_and_the_gate_agree() -> None:
    """Whoever the card counts as callable passes the gate itself inside the hours, and whoever it skips is refused with the same word."""
    from datetime import datetime

    noon = datetime(2026, 12, 22, 12, 0, tzinfo=gate.IST)
    for change in ({}, {"enquiry_age_days": 8}, {"proof": False, "enquiry_age_days": None}, {"weekly_calls": 1}, {"prospect": True}):
        facts = {**GOOD, **change}
        f = gate.OutboundFacts(number="+919000000011", purpose="sales_followup", now=noon, hours=gate.Hours(range(1, 8), 600, 1260), approval="task", approval_valid=True, can_contact=True, prospect=facts["prospect"], proof_of_request=facts["proof"],
                               enquiry_age_days=facts["enquiry_age_days"], calls_to_contact_this_week=facts["weekly_calls"], own_number_verified=True, usage_ack=True, opening_line="AI assistant")
        said = gate.check_outbound(outbound()._gate, f)
        assert (said.reason if isinstance(said, gate.Refused) else None) == outbound().person_reason("sales_followup", facts)


class Real:
    """A real dialer as the service sees it."""

    def __init__(self, blocked: str | None = None) -> None:
        self.blocked = blocked

    def start(self, *_: Any) -> None: ...

    def may_ring(self, phone: str) -> bool:
        return True

    def person_reason(self, facts: dict[str, Any]) -> str | None:
        return outbound().person_reason("sales_followup", facts)

    def workspace_reason(self, token: str, tenant_id: uuid.UUID) -> str | None:
        return self.blocked

    def call(self, **_: Any) -> Any:
        raise AssertionError("a real call is never made from the owner's own request")


def person(n: int) -> Person:
    return Person(uuid.UUID(int=100 + n), uuid.UUID(int=200 + n), f"P{n}", "+91 90000 00011", "new", "", "granted", "granted", False, False, False)


def test_people_the_gate_would_refuse_are_skipped_with_its_word_and_a_person_without_facts_too() -> None:
    from tests.dr_tasks_fakes import FakeTasksRepository

    repo = FakeTasksRepository()
    a, b, c = person(1), person(2), person(3)
    repo.facts = {str(a.lead_id): GOOD, str(b.lead_id): {**GOOD, "enquiry_age_days": 30}}
    reasons = TasksService(repo, Real())._person_reasons("tok", T)   # type: ignore[arg-type]
    assert reasons([a, b, c]) == {b.contact_id: "enquiry_too_old", c.contact_id: "no_proof_of_request"}
    assert TasksService(repo, FakeDialer())._person_reasons("tok", T) is None   # a pretend setup counts as before


@pytest.mark.parametrize(("dialer", "school", "why"), [(NoDialer(), False, "calling_not_on"), (Real("no_own_number"), False, "no_own_number"), (Real(), True, "school_rule"), (Real(), False, None), (FakeDialer(), False, None)])
def test_the_words_of_calling_not_available(dialer: Any, school: bool, why: str | None) -> None:
    from tests.dr_tasks_fakes import FakeTasksRepository

    assert TasksService(FakeTasksRepository(school=school), dialer).calls_blocked("tok", T, False) == why


def settings(**kw: Any) -> Any:
    return SimpleNamespace(**{"tasks_dialer": "", "telephony_outbound": True, "api_env": "production", "telephony_mode": "live", "telephony_max_call_s": 180, "outreach_dialer": "voicelink", "outreach_api_url": "https://api.example.com",
                              "public_base_url": "https://api.example.com", "outreach_test_dialer": "", "outreach_calls_per_run": 5, **kw})


def test_one_switch_opens_real_list_calls_and_there_is_no_second_road() -> None:
    phone = SimpleNamespace(outbound=SimpleNamespace(on_sandbox=lambda _: False, may_ring=lambda _: True), outbound_repo=object())
    assert isinstance(build_tasks_dialer(settings(), phone), NoDialer)
    assert hasattr(build_tasks_dialer(settings(tasks_dialer="voicelink"), phone), "start")
    assert build_named_dialer(settings(), phone, NoDialer()) is None   # live: one named person needs the same switch as a list
    assert build_named_dialer(settings(telephony_mode="sandbox"), phone, NoDialer()) is not None


def test_the_worker_asks_only_with_the_real_dialer_and_reads_a_404_as_off() -> None:
    assert build_task_calls_pass(settings(outreach_dialer="")) is None and build_task_calls_pass(settings(outreach_api_url="https://elsewhere.example.com")) is None
    assert build_task_calls_pass(settings()) is not None
    seen: list[httpx.Request] = []

    def answer(code: int) -> TaskCallsPass:
        def handler(r: httpx.Request) -> httpx.Response:
            seen.append(r)
            return httpx.Response(code, json={"collected": 0, "started": 1, "refused": 0, "held": 0, "failed": 0})

        return TaskCallsPass("https://api.example.com/", client=httpx.Client(transport=httpx.MockTransport(handler)))

    assert answer(404).run("tok") is None and answer(500).run("tok") is None and answer(200).run("tok") == {"collected": 0, "started": 1, "refused": 0, "held": 0, "failed": 0}
    assert str(seen[0].url) == "https://api.example.com/v1/internal/tasks/calls" and seen[0].headers["authorization"] == "Bearer tok"


@pytest.mark.parametrize(("why", "code"), [("outbound_paused_by_staff", "calls_not_available"), ("calling_not_on", "cannot_ring")])
def test_an_approve_is_refused_when_calling_went_off_after_the_card(why: str, code: str) -> None:
    before = SimpleNamespace(status="planned", language="en", plan=SimpleNamespace(channel="call", calls_available=False, calls_blocked_reason=why, consent=None))
    service = TasksService(SimpleNamespace(approve=lambda *_: pytest.fail("approved")), Real())   # type: ignore[arg-type]
    service.get = lambda *_: before   # type: ignore[method-assign, assignment]
    with pytest.raises(ApiError) as caught:
        service.approve("tok", T, TASK, "0" * 64, None)
    assert (caught.value.status_code, caught.value.code) == (409, code) and caught.value.extra == {"reason": why}


def test_a_real_call_plan_never_promises_the_whatsapp_after_it_and_leaves_out_whom_the_gate_refuses() -> None:
    from app.tasks.models import PlanDraft
    from app.tasks.planner import build_plan
    from app.tasks.resolver import DbContactSource
    from tests.dr_tasks_fakes import FakeDb, plan_answer

    draft = PlanDraft.model_validate(plan_answer(channel="both"))
    source = DbContactSource(FakeDb())
    plain = build_plan(draft, source=source, language="en", provided=None, school=False)
    assert plain.plan is not None and plain.plan["channel"] == "both"
    callable_before = plain.plan["contacts_total"]
    first = next(p for p in plain.people if p.contact_id not in plain.skips)
    real = build_plan(draft, source=source, language="en", provided=None, school=False, person_reasons=lambda people: {first.contact_id: "enquiry_too_old"})
    assert real.plan is not None and real.plan["channel"] == "call" and real.plan["follow_up"]["kind"] == "none" and "calls_only" in real.plan["notes"]
    assert real.plan["contacts_total"] == callable_before - 1 and real.plan["consent"]["reason_counts"]["enquiry_too_old"] == 1 and real.skips[first.contact_id] == "enquiry_too_old"


@pytest.mark.parametrize(("hour", "date", "yes"), [(9, "2026-12-22", False), (10, "2026-12-22", True), (20, "2026-12-22", True), (21, "2026-12-22", False), (12, "2026-12-23", False)])
def test_the_chat_says_calling_now_only_when_a_call_may_go_out_now(hour: int, date: str, yes: bool) -> None:
    from datetime import datetime

    from app.turns.service import _callable_now

    assert _callable_now(SimpleNamespace(date=date, from_minute=540, to_minute=1260), datetime(2026, 12, 22, hour, 5 if hour != 21 else 0, tzinfo=gate.IST)) is yes


def test_with_calling_off_the_tasks_screen_still_shows_who_and_why_and_a_conversation_keeps_the_plain_sentence() -> None:
    from tests.dr_tasks_fakes import FakeTasksRepository

    repo = FakeTasksRepository()
    a, b = person(1), person(2)
    repo.facts = {str(a.lead_id): GOOD, str(b.lead_id): {**GOOD, "enquiry_age_days": 30}}
    service = TasksService(repo, NoDialer(), counter=Real())
    assert service._can_ring_for(True)("+919000000011", False) and not service._can_ring_for(False)("+919000000011", False)
    assert not service._can_ring_for(True)("+919000000011", True)   # one named person: the plain sentence, as before
    reasons = service._person_reasons("tok", T)
    assert reasons([a, b]) == {b.contact_id: "enquiry_too_old"}   # the same count as after the switch
    assert service.calls_blocked("tok", T, False) == "calling_not_on" and not service.by_worker
    assert TasksService(repo, NoDialer())._person_reasons("tok", T) is None and TasksService(repo, FakeDialer(), counter=Real())._person_reasons("tok", T) is None


@pytest.mark.parametrize(("clock", "day"), [("2026-12-21T18:12:00+00:00", "2026-12-22"), ("2026-12-21T13:29:00+00:00", "2026-12-21"), ("2026-12-21T13:30:00+00:00", "2026-12-22")])
def test_a_plan_asked_for_after_its_hours_is_dated_tomorrow(clock: str, day: str) -> None:
    from datetime import datetime

    from app.tasks.models import PlanDraft
    from app.tasks.planner import build_plan
    from app.tasks.resolver import DbContactSource
    from tests.dr_tasks_fakes import FakeDb, plan_answer

    draft = PlanDraft.model_validate(plan_answer(window={"date": "today", "from_minute": 600, "to_minute": 1140}))   # 10:00 to 19:00 India time
    planned = build_plan(draft, source=DbContactSource(FakeDb()), language="en", provided=None, school=False, now=datetime.fromisoformat(clock))
    assert planned.plan is not None and planned.plan["window"]["date"] == day


def test_the_largest_page_of_people_never_asks_the_database_for_more_than_it_gives() -> None:
    asked: list[int] = []

    def contacts(_t: str, _n: uuid.UUID, _i: uuid.UUID, _s: str | None, limit: int, _a: int | None) -> list[dict[str, Any]]:
        asked.append(limit)
        return []

    TasksService(cast(Any, SimpleNamespace(contacts=contacts)), cast(Any, Real())).contacts("tok", T, TASK, None, 200, None)
    assert asked == [200]
