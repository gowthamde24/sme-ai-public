"""RC-VISIT1 (21 Dec 2026): people who visited or spoke to the shop. Only the upload's own list carries the visit to the gate; the refusals; the opening says why; off = 404."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.config import Settings
from app.errors import ApiError
from app.opening import render
from app.opening.source_phrase import VISIT_PHRASES, asked_of, visit_tag
from app.telephony import gate
from app.telephony.plivo_outbound import FactsUnread, opening_for
from app.telephony.plivo_tasks import PlivoTaskDialer
from app.visit_lists.service import STATEMENT, STATEMENT_VERSION, VisitLists, asked_ok
from tests.test_list_calls import CONTACT, GOOD, TASK, T, outbound, row

NOON = datetime(2026, 12, 22, 12, 0, tzinfo=gate.IST)
NO_REQUEST = {**GOOD, "proof": False, "proof_source": None, "enquiry_age_days": None}


def decide(**kw: Any) -> str | None:
    base: dict[str, Any] = {"number": "+919000000011", "purpose": "sales_followup", "now": NOON, "hours": gate.Hours(range(1, 8), 600, 1260), "approval": "task", "approval_valid": True, "can_contact": True, "own_number_verified": True, "usage_ack": True,
                            "opening_line": "AI assistant"}
    said = gate.check_outbound(outbound()._gate, gate.OutboundFacts(**{**base, **kw}))
    return said.reason if isinstance(said, gate.Refused) else None


@pytest.mark.parametrize(("facts", "why"), [
    ({"visit_age_days": 0}, None), ({"visit_age_days": 7}, None), ({"visit_age_days": 8}, "enquiry_too_old"), ({"visit_age_days": -1}, "enquiry_too_old"), ({}, "no_proof_of_request"),
    ({"visit_age_days": 1, "suppressed": True}, "suppressed"), ({"visit_age_days": 1, "can_contact": False}, "no_consent"), ({"visit_age_days": 1, "dnd": "yes"}, "dnd"), ({"visit_age_days": 1, "calls_to_contact_this_week": 1}, "weekly_limit"),
    ({"visit_age_days": 1, "prospect": True}, "prospect_no_ai_call"), ({"visit_age_days": 1, "own_number_verified": False}, "no_own_number"), ({"visit_age_days": 1, "usage_ack": False}, "usage_not_accepted"),
    ({"visit_age_days": 1, "platform_paused": True}, "outbound_paused_by_staff"), ({"visit_age_days": 1, "billing_ok": False}, "billing_blocked"), ({"visit_age_days": 1, "calls_today": 20, "daily_cap": 20}, "daily_cap"),
    ({"visit_age_days": 1, "approval_valid": False}, "not_approved"), ({"visit_age_days": 1, "now": NOON.replace(hour=9)}, "outside_window"), ({"visit_age_days": 1, "now": NOON.replace(hour=21)}, "outside_window")])
def test_the_gate_with_a_visit(facts: dict[str, Any], why: str | None) -> None:
    assert decide(**facts) == why


def test_the_card_counts_a_visit_only_when_it_is_handed_one() -> None:
    assert outbound().person_reason("sales_followup", {**NO_REQUEST, "visit_age_days": 3}) is None
    assert outbound().person_reason("sales_followup", {**NO_REQUEST, "visit_age_days": 8}) == "enquiry_too_old"
    assert outbound().person_reason("sales_followup", NO_REQUEST) == "no_proof_of_request"


class Placer:
    def __init__(self) -> None:
        self.kw: dict[str, Any] = {}

    def place(self, token: str, tenant: uuid.UUID, phone: str, **kw: Any) -> Any:
        self.kw = kw
        return SimpleNamespace(call_id=uuid.uuid4())


@pytest.mark.parametrize("on", [True, False])
def test_only_with_the_switch_on_is_the_visit_asked_for_and_the_call_is_about_it_alone(on: bool) -> None:
    asked: list[Any] = []

    def visit(*args: Any) -> dict[str, Any]:
        asked.append(args)
        return {"visited_on": "2026-12-20", "asked_about": "cotton sarees", "age_days": 2}

    placer = Placer()
    dialer = PlivoTaskDialer(cast(Any, placer), cast(Any, SimpleNamespace(visit=visit)))
    dialer.visit_calls = on
    dialer.start(row(goal="Sell the festival offer"), "tok")
    if on:
        assert asked == [("tok", T, TASK, CONTACT)] and placer.kw["visit"]["asked_about"] == "cotton sarees"
        assert "cotton sarees" in placer.kw["goal"] and "No offers" in placer.kw["goal"] and "festival" not in placer.kw["goal"]
    else:
        assert asked == [] and placer.kw["visit"] is None


def test_a_visit_that_cannot_be_read_is_no_call_and_no_word_about_the_person() -> None:
    def broken(*_: Any) -> dict[str, Any]:
        raise RuntimeError("down")

    placer = Placer()
    dialer = PlivoTaskDialer(cast(Any, placer), cast(Any, SimpleNamespace(visit=broken)))
    dialer.visit_calls = True
    with pytest.raises(FactsUnread):   # without the visit the gate would have closed them as "never asked us to call"
        dialer.start(row(), "tok")
    assert not hasattr(placer, "kw") or not placer.kw


@pytest.mark.parametrize("language", sorted(VISIT_PHRASES))
@pytest.mark.parametrize("say_ai", [True, False])
def test_the_opening_says_why_we_call_even_when_the_owner_wrote_a_greeting(language: str, say_ai: bool) -> None:
    tag = visit_tag("cotton sarees")
    said = render.compose_opening(language, owner_line="Hello, welcome to {business}!", mention_ai=say_ai, assistant=None, business="Ravi Textiles", source_tag=tag)
    assert "cotton sarees" in said and "welcome" not in said and "{" not in said
    if language in render._OPENERS:
        assert render.says_ai(said) is say_ai
    assert "cotton sarees" in str(opening_for("goal", language, say_ai=say_ai, source_tag=tag))


def test_what_was_asked_can_never_be_a_placeholder_and_ordinary_tags_are_untouched() -> None:
    assert asked_of(visit_tag("a {business} saree")) == "a business saree"
    assert asked_of("website_form") is None and asked_of(None) is None


@pytest.mark.parametrize(("text", "ok"), [("cotton sarees", True), ("2BHK flat price", True), ("Diwali offer 20%", False), ("discount on tiles", False), ("see www.example.com", False), ("పండగ ఆఫర్", False), ("offering tray", True)])
def test_what_they_asked_is_their_question_never_an_offer(text: str, ok: bool) -> None:
    assert asked_ok(text) is ok


class Rpc:
    def __init__(self, **answers: Any) -> None:
        self.answers, self.calls = answers, []   # type: ignore[var-annotated]

    def object(self, token: str, name: str, args: dict[str, Any]) -> Any:
        self.calls.append((name, args))
        return self.answers[name]

    call = object


def person(**kw: Any) -> dict[str, Any]:
    return {"name": "Asha", "phone": "9000000011", "visited_on": "2026-12-20", "asked_about": "cotton sarees", **kw}


def test_the_upload_needs_the_confirmation_and_keeps_the_exact_words() -> None:
    rpc = Rpc(visit_list_add={"added": 1, "left_out": [{"row": 1, "reason": "visit_too_old"}], "call_until": "2026-12-27"})
    lists = VisitLists(cast(Any, rpc), object())
    lid = uuid.uuid4()
    with pytest.raises(ApiError) as no:
        lists.add("tok", T, lid, STATEMENT_VERSION, False, [person()])
    with pytest.raises(ApiError) as old:
        lists.add("tok", T, lid, "visit-old", True, [person()])
    assert (no.value.status_code, no.value.code, old.value.status_code, old.value.code) == (422, "consent_required", 409, "statement_changed") and rpc.calls == []
    out = lists.add("tok", T, lid, STATEMENT_VERSION, True, [person(asked_about="20% discount"), person(), person(visited_on="2026-11-01")])
    assert out["added"] == 1 and out["left_out"] == [{"row": 0, "reason": "asked_about_not_allowed"}, {"row": 2, "reason": "visit_too_old"}]   # row numbers are the sender's own
    assert rpc.calls[0][1]["p_statement"] == STATEMENT == "These people visited or spoke to us and agreed to a call."
    assert lists.add("tok", T, lid, STATEMENT_VERSION, True, [person(asked_about="coupon")]) == {"list_id": str(lid), "added": 0, "left_out": [{"row": 0, "reason": "asked_about_not_allowed"}], "call_until": None}


def listed(n: int, **kw: Any) -> dict[str, Any]:
    return {"contact_id": str(uuid.UUID(int=n)), "lead_id": str(uuid.UUID(int=100 + n)), "visited_on": "2026-12-20", "asked_about": "x", "age_days": 2, "phone": True, "phone_consent": "granted", "suppressed": False, "erased": False, "archived": False, **kw}


def test_the_plan_is_one_ordinary_task_that_waits_for_the_owner() -> None:
    people = [listed(1), listed(2, age_days=8), listed(3, suppressed=True), listed(4, phone_consent="withdrawn")]
    rpc = Rpc(visit_list_get={"task_id": None, "people": people}, visit_list_task=True)
    saved: list[dict[str, Any]] = []
    repo = SimpleNamespace(call_facts=lambda _t, _n, ids: {str(i): NO_REQUEST for i in ids}, save=lambda _t, args: saved.append(args))
    tasks = SimpleNamespace(repository=repo, get=lambda *_: "the task", set_state=lambda *_: pytest.fail("cancelled"))
    dialer = SimpleNamespace(person_reason=lambda facts: outbound().person_reason("sales_followup", facts))
    assert VisitLists(cast(Any, rpc), dialer).plan(tasks, "tok", T, uuid.uuid4(), "te") == cast(Any, "the task")
    args = saved[0]
    assert args["p_status"] == "planned" and args["p_template"] == "custom" and args["p_plan"]["audience"] == {"kind": "list", "count": 4} and args["p_plan"]["contacts_total"] == 1
    assert [c["skip_reason"] for c in args["p_contacts"]] == [None, "enquiry_too_old", "suppressed", "opted_out"]
    assert rpc.calls[-1][0] == "visit_list_task" and rpc.calls[-1][1]["p_task_id"] == args["p_task_id"]


def test_a_list_has_one_plan_and_a_race_never_leaves_a_second() -> None:
    done = str(uuid.uuid4())
    tasks: Any = SimpleNamespace(get=lambda _t, _n, i: i)
    assert VisitLists(cast(Any, Rpc(visit_list_get={"task_id": done, "people": []})), object()).plan(tasks, "tok", T, uuid.uuid4(), "en") == uuid.UUID(done)
    cancelled: list[Any] = []
    tasks = SimpleNamespace(repository=SimpleNamespace(call_facts=lambda *_: {}, save=lambda *_: None), set_state=lambda *a: cancelled.append(a[-1]))
    with pytest.raises(ApiError) as caught:
        VisitLists(cast(Any, Rpc(visit_list_get={"task_id": None, "people": [listed(1)]}, visit_list_task=False)), object()).plan(tasks, "tok", T, uuid.uuid4(), "en")
    assert caught.value.code == "plan_exists" and cancelled == ["cancel"]


def test_the_switch_is_off_by_default() -> None:
    assert Settings.model_fields["visit_calls"].default is False and PlivoTaskDialer.visit_calls is False


def test_the_in_app_assistant_can_never_confirm_the_statement_for_the_shop() -> None:
    import app.main as main
    from app.assistant_tools import catalog

    found = [d for d in catalog.decide(catalog.operations(main.app.openapi())) if catalog.tail(d.op.path) == "/visit-lists" and d.op.method == "POST"]
    assert [d.screen_only for d in found] == ["owner_says_so"] and not found[0].tool
