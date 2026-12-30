"""The owner's morning page (docs/contracts/today-morning.md): GET /today/morning. The database's numbers, timeline and facts (pgTAP 357) are faked; here: the shape, the status and its blockers, the
heads-up strip, the set-up steps, the roles, and that nothing is invented."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.ai_team import routes as ai_routes
from app.today import morning
from app.today.models import NeedsYouItem
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.test_at_ai_team import FakeRepo as FakeDay
from tests.test_at_ai_team import raw_day
from tests.today_fakes import FakeTodayRepository, empty_today

ID = str(uuid.UUID(int=9))
AT = "2026-12-09T09:30:00+00:00"
URL = f"/v1/tenants/{TENANT_A.id}/today/morning"


def facts(**over: Any) -> dict[str, Any]:
    base = {"has_phone_number": True, "whatsapp_connected": True, "sending_on": True, "quiet_now": False, "has_products": True, "has_connections": True,
            "members_total": 2, "members_on": 1, "has_test_call": True}
    base.update(over)
    return base


def raw(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "date": "2026-12-09",
        "numbers": {"today": {"calls_answered": 4, "calls_missed": 1, "new_enquiries": 3, "visits_booked": 2, "whatsapp_sent": 9},
                    "yesterday": {"calls_answered": 6, "calls_missed": 0, "new_enquiries": 1, "visits_booked": 0, "whatsapp_sent": 5}},
        "whatsapp_waiting": 2,
        "coming_up": [{"at": "2026-12-09T10:30:00+05:30", "kind": "visit", "who": "Ramesh K", "ref": {"type": "lead", "id": ID}}],
        "facts": facts(),
    }
    base.update(over)
    return base


def item(kind: str, ttype: str = "billing") -> dict[str, Any]:
    return {"kind": kind, "id": ID, "customer": "Harbour Retail", "city": None, "agent": "followup_desk", "summary": "x", "ref": "", "at": AT, "amount_paise": None, "target": {"type": ttype, "id": ID}}


def world(morning_raw: Any = None, needs: list[dict[str, Any]] | None = None) -> tuple[Any, FakeTodayRepository]:
    ai_routes._cache.clear()  # noqa: SLF001
    today = FakeTodayRepository()
    base = empty_today()
    base["needs_you"] = needs or []
    today.today = {TENANT_A.id: base, TENANT_B.id: empty_today()}
    today.morning_raw = {TENANT_A.id: morning_raw if morning_raw is not None else raw(), TENANT_B.id: raw()}
    client, _ = make_client(today=today, ai_team=FakeDay(raw_day()))
    return client, today


def get(client: Any, user: str = "a_owner") -> Any:
    return client.get(URL, headers=auth(user))


def test_the_page_in_one_read() -> None:
    client, today = world(needs=[item("topup_low"), item("quote_approval", "quote")])
    r = get(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"date", "business_name", "status", "needs_you", "numbers", "coming_up", "team", "heads_up", "get_started", "credits"}
    assert body["business_name"] == "Tenant A" and body["date"] == "2026-12-09" and body["credits"] is None
    assert body["numbers"]["calls_answered"] == {"today": 4, "yesterday": 6} and body["numbers"]["whatsapp_waiting"] == 2
    assert body["needs_you"]["total"] == 2 and [i["kind"] for i in body["needs_you"]["items"]] == ["topup_low", "quote_approval"]
    assert body["coming_up"][0]["kind"] == "visit" and body["coming_up"][0]["who"] == "Ramesh K" and body["coming_up"][0]["ref"] == {"type": "lead", "id": ID}
    assert [t["helper"] for t in body["team"]][:3] == ["lead_catcher", "lead_finder", "caller"] and all(set(t) == {"helper", "state", "did_today", "next_run_at"} for t in body["team"])
    assert body["status"] == {"state": "on", "needs_you": 2, "blockers": []}
    assert body["get_started"] is None   # every step is done
    assert [c[0] for c in today.calls].count("morning") == 1


def test_the_needs_you_list_is_the_first_five_and_the_total_is_the_true_count() -> None:
    client, _ = world(needs=[item("quote_approval", "quote") for _ in range(7)])
    body = get(client).json()
    assert body["needs_you"]["total"] == 7 and len(body["needs_you"]["items"]) == 5 and body["status"]["needs_you"] == 7


@pytest.mark.parametrize(
    ("over", "state", "blockers"),
    [
        ({"members_total": 0, "members_on": 0}, "setup", ["no_team_member"]),
        ({"members_total": 2, "members_on": 0}, "paused", ["team_paused"]),
        ({"has_phone_number": False}, "on", ["needs_phone_number"]),
        ({"whatsapp_connected": False}, "on", ["whatsapp_not_connected"]),
        ({"sending_on": False}, "on", ["sending_stopped"]),
        ({"members_total": 0, "members_on": 0, "has_phone_number": False, "whatsapp_connected": False}, "setup", ["no_team_member", "needs_phone_number", "whatsapp_not_connected"]),
    ],
)
def test_the_state_and_what_blocks_it(over: dict[str, Any], state: str, blockers: list[str]) -> None:
    client, _ = world(raw(facts=facts(**over)))
    status = get(client).json()["status"]
    assert status["state"] == state and [b["key"] for b in status["blockers"]] == blockers
    refs = {b["key"]: b["ref"] for b in status["blockers"]}
    assert refs.get("needs_phone_number", "phone_numbers") == "phone_numbers" and refs.get("sending_stopped") is None   # only Stack19 can end a stopped sending


def test_the_heads_up_strip_says_only_what_is_true() -> None:
    client, _ = world(raw(facts=facts(quiet_now=True)), needs=[item("topup_empty"), item("topup_low"), item("crm_push_failing"), item("message_needs_change")])
    heads = get(client).json()["heads_up"]
    assert [h["kind"] for h in heads] == ["credits_low", "tool_disconnected", "template_needs_change", "quiet_hours"]   # one of each, in the order they were met
    assert heads[0]["target_type"] == "billing" and heads[3]["target_type"] is None
    quiet, _ = world()
    assert get(quiet).json()["heads_up"] == []


def test_the_set_up_steps_stay_until_every_one_is_done() -> None:
    client, _ = world(raw(facts=facts(has_products=False, has_test_call=False)))
    steps = get(client).json()["get_started"]["steps"]
    assert steps == [{"key": "connect_tools", "done": True}, {"key": "add_member", "done": True}, {"key": "add_products", "done": False}, {"key": "test_call", "done": False}]
    fresh, _ = world(raw(facts=facts(has_connections=False, whatsapp_connected=False, members_total=0, members_on=0, has_products=False, has_test_call=False)))
    assert [s["done"] for s in get(fresh).json()["get_started"]["steps"]] == [False, False, False, False]


def test_a_viewer_gets_no_team_lines_and_a_sales_person_does() -> None:
    client, _ = world(raw(coming_up=[]))
    assert get(client, "a_viewer").json()["team"] == []
    assert len(get(client, "a_sales").json()["team"]) > 0


def test_a_failing_team_read_leaves_the_page_whole() -> None:
    ai_routes._cache.clear()  # noqa: SLF001

    class Broken:
        def day(self, *a: Any) -> Any:
            raise RuntimeError("down")

    today = FakeTodayRepository()
    today.today = {TENANT_A.id: empty_today()}
    today.morning_raw = {TENANT_A.id: raw()}
    client, _ = make_client(today=today, ai_team=Broken())
    r = get(client)
    assert r.status_code == 200 and r.json()["team"] == []


def test_sign_in_and_the_workspace_are_required() -> None:
    client, today = world()
    assert client.get(URL).status_code == 401
    assert client.get(f"/v1/tenants/{TENANT_B.id}/today/morning", headers=auth("a_owner")).status_code == 404
    assert today.calls == []


def test_an_unreadable_answer_is_a_bad_gateway_not_a_guess() -> None:
    client, _ = world(morning_raw="nonsense")
    assert get(client).status_code == 502


def test_the_summary_can_carry_it_as_an_opt_in_section() -> None:
    from app.bootstrap import today_summary

    assert "morning" in today_summary.OPT_IN_NAMES


def test_shape_morning_never_invents_a_missing_number() -> None:
    from app.today.service import shape_today

    out = morning.shape_morning({"date": "2026-12-09"}, shape_today(empty_today()), None, "Shop")
    assert out.numbers.calls_answered.today == 0 and out.coming_up == [] and out.team == [] and out.status.state == "setup"
    assert isinstance(NeedsYouItem, type)


class FakeWallet:
    def __init__(self, answer: Any) -> None:
        self.answer = answer

    def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> Any:
        """Shaped like the real PricingService.balance: an object with balance_paise (30 Dec 2026: this fake returned a dict, which hid that the route called .get() on the real BalanceOut)."""
        if isinstance(self.answer, Exception):
            raise self.answer
        from types import SimpleNamespace

        return SimpleNamespace(balance_paise=self.answer.get("balance_paise"))


def _with_wallet(answer: Any) -> Any:
    ai_routes._cache.clear()  # noqa: SLF001
    today = FakeTodayRepository()
    today.today = {TENANT_A.id: empty_today()}
    today.morning_raw = {TENANT_A.id: raw()}
    client, _ = make_client(today=today, ai_team=FakeDay(raw_day()), pricing=FakeWallet(answer))
    return client


def test_credits_are_the_wallets_whole_rupees_rounded_down() -> None:
    assert get(_with_wallet({"balance_paise": 12_345})).json()["credits"] == {"balance": 123}   # Rs 123.45 -> 123 credits
    assert get(_with_wallet({"balance_paise": 99})).json()["credits"] == {"balance": 0}
    assert get(_with_wallet({"balance_paise": 0})).json()["credits"] == {"balance": 0}


def test_credits_are_null_when_billing_is_off_or_the_wallet_cannot_be_read() -> None:
    assert get(world()[0]).json()["credits"] is None   # no billing v2 in this world
    assert get(_with_wallet(RuntimeError("down"))).json()["credits"] is None
    for odd in ({}, {"balance_paise": None}, {"balance_paise": "12"}, {"balance_paise": True}):
        assert get(_with_wallet(odd)).json()["credits"] is None


class FakeVisits:
    def __init__(self, answer: Any) -> None:
        self.answer = answer

    def settings_get(self, token: str, tenant_id: uuid.UUID) -> Any:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class FakeCallSettings:
    def __init__(self, handover: list[Any] | Exception) -> None:
        self.handover = handover

    def get(self, token: str, tenant_id: uuid.UUID) -> Any:
        if isinstance(self.handover, Exception):
            raise self.handover
        from types import SimpleNamespace

        return SimpleNamespace(settings=SimpleNamespace(handover=self.handover))


def _steps(visits: Any, call_settings: Any, **over: Any) -> list[dict[str, Any]]:
    ai_routes._cache.clear()  # noqa: SLF001
    today = FakeTodayRepository()
    today.today = {TENANT_A.id: empty_today()}
    today.morning_raw = {TENANT_A.id: raw(facts=facts(has_products=False, **over))}
    client, _ = make_client(today=today, ai_team=FakeDay(raw_day()), visits=visits, call_settings=call_settings)
    steps: list[dict[str, Any]] = get(client).json()["get_started"]["steps"]
    return steps


def test_the_hours_and_the_handover_person_are_two_more_steps_read_from_their_own_settings() -> None:
    steps = _steps(FakeVisits({"is_default": True}), FakeCallSettings([]))
    assert {s["key"]: s["done"] for s in steps}["opening_hours"] is False and {s["key"]: s["done"] for s in steps}["handover_rules"] is False
    done = _steps(FakeVisits({"is_default": False}), FakeCallSettings([object()]))
    assert {s["key"]: s["done"] for s in done}["opening_hours"] is True and {s["key"]: s["done"] for s in done}["handover_rules"] is True


def test_a_step_that_cannot_be_read_is_left_out_never_guessed() -> None:
    steps = _steps(FakeVisits(RuntimeError("down")), FakeCallSettings(RuntimeError("down")))
    assert [s["key"] for s in steps] == ["connect_tools", "add_member", "add_products", "test_call"]
    no_settings = _steps(None, None)
    assert [s["key"] for s in no_settings] == ["connect_tools", "add_member", "add_products", "test_call"]
