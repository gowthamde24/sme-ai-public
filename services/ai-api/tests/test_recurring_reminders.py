"""Recurring reminders (docs/contracts/recurring-reminders.md): the routes (roles, the flag, the shapes, the refusals), the worker's pass and its place in the tick, and the settings. The database (pgTAP 361)
proves the schedule, the idempotence and every refusal; here the API keeps its promises about who may do what and what a caller sees."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.config import Settings
from app.recurring.errors import NOT_READY_TEXT, ReminderNotReadyError, ReminderStateError
from app.recurring.runner import RecurringRunner
from app.tenancy.repository import TokenRejected, UpstreamError
from tests.fakes import TENANT_A, auth, make_client

BASE = f"/v1/tenants/{TENANT_A.id}/recurring-reminders"
RID = "22222222-2222-4222-8222-222222222222"
CONTACT = "33333333-3333-4333-8333-333333333333"
TPL = "44444444-4444-4444-8444-444444444444"
NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC).isoformat()


def reminder_row(rid: str = RID, status: str = "active", **extra: Any) -> dict[str, Any]:
    return {
        "id": rid, "name": "Monthly rent", "channel": "whatsapp", "language": "en", "wa_template_id": TPL, "message_text": "Hello {{name}}, your rent is due on {{due_date}}.",
        "repeat": {"unit": "month", "every": 1, "anchor_date": "2027-01-05"}, "steps": [{"offset_days": -3, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}], "status": status,
        "contacts_count": 1, "next_due": "2027-01-05", "last_due_date": None, "occurrences": 0, "last_campaign_id": None, "created_by": str(uuid.uuid4()),
        "created_at": NOW, "updated_at": NOW, "paused_at": None, "deleted_at": None, **extra,
    }  # fmt: skip


def body(**extra: Any) -> dict[str, Any]:
    return {
        "id": RID, "name": "Monthly rent", "channel": "whatsapp", "language": "en", "wa_template_id": TPL, "message_text": "Hello {{name}}, your rent is due on {{due_date}}.",
        "repeat": {"unit": "month", "every": 1, "anchor_date": "2027-01-05"}, "steps": [{"offset_days": -3, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}],
        "contacts": [{"contact_id": CONTACT}], **extra,
    }  # fmt: skip


class FakeRecurring:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.replay = False
        self.refuse: Exception | None = None
        self.status = "active"

    def save(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("save", args))
        if self.refuse is not None:
            raise self.refuse
        return {"reminder": reminder_row(args["p_reminder_id"]), "created": not self.replay}

    def get(self, token: str, tenant_id: uuid.UUID, reminder_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("get", {"id": str(reminder_id)}))
        return {**reminder_row(str(reminder_id)), "upcoming": ["2027-01-05", "2027-02-05", "2027-03-05"], "contacts": [{"contact_id": CONTACT, "reference": None, "name": "Asha"}]}

    def list_reminders(self, token: str, tenant_id: uuid.UUID, status: str | None, limit: int, after: Any) -> list[dict[str, Any]]:
        self.calls.append(("list", {"status": status, "limit": limit, "after": after}))
        return [reminder_row(str(uuid.uuid4())) for _ in range(2)]

    def set_state(self, token: str, tenant_id: uuid.UUID, reminder_id: uuid.UUID, action: str) -> dict[str, Any]:
        self.calls.append((action, {"id": str(reminder_id)}))
        if self.refuse is not None:
            raise self.refuse
        return {"reminder": reminder_row(str(reminder_id), status={"pause": "paused", "resume": "active", "delete": "deleted"}[action]), "campaigns_moved": 1}


def client(fake: FakeRecurring | None = None) -> tuple[Any, FakeRecurring]:
    fake = fake or FakeRecurring()
    c, _ = make_client(recurring=fake)
    return c, fake


# ------------------------------------------------------------------------------------------------------------------------------------ the flag
def test_the_routes_answer_404_while_the_flag_is_off() -> None:
    c, _ = make_client()   # no repository: RECURRING_REMINDERS is off
    for method, url in (("get", BASE), ("get", f"{BASE}/{RID}"), ("post", f"{BASE}/{RID}/pause"), ("post", f"{BASE}/{RID}/resume"), ("delete", f"{BASE}/{RID}")):
        assert getattr(c, method)(url, headers=auth("a_owner")).status_code == 404, url
    assert c.post(BASE, json=body(), headers=auth("a_owner")).status_code == 404


def test_the_flag_is_off_by_default() -> None:
    assert Settings(_env_file=None).recurring_reminders is False   # type: ignore[call-arg]


# ------------------------------------------------------------------------------------------------------------------------------------ the roles
def test_only_the_owner_creates_owner_and_admin_move_and_owner_admin_and_sales_read() -> None:
    c, fake = client()
    assert c.post(BASE, json=body(), headers=auth("a_owner")).status_code == 201
    for user in ("a_owner", "a_admin"):
        for action in ("pause", "resume"):
            assert c.post(f"{BASE}/{RID}/{action}", headers=auth(user)).status_code == 200, (user, action)
        assert c.delete(f"{BASE}/{RID}", headers=auth(user)).status_code == 200, user
    for user in ("a_owner", "a_admin", "a_sales"):
        assert c.get(BASE, headers=auth(user)).status_code == 200, user
        assert c.get(f"{BASE}/{RID}", headers=auth(user)).status_code == 200, user
    fake.calls.clear()
    # nobody else writes: a Sales person, a Viewer, a stranger and a signed-out caller reach no data
    for user, code in (("a_admin", 403), ("a_sales", 403), ("a_viewer", 403), ("outsider", 404)):
        assert c.post(BASE, json=body(), headers=auth(user)).status_code == code, user
    for user, code in (("a_sales", 403), ("a_viewer", 403), ("outsider", 404)):
        assert c.post(f"{BASE}/{RID}/pause", headers=auth(user)).status_code == code, user
        assert c.post(f"{BASE}/{RID}/resume", headers=auth(user)).status_code == code, user
        assert c.delete(f"{BASE}/{RID}", headers=auth(user)).status_code == code, user
    assert c.get(BASE, headers=auth("a_viewer")).status_code == 403
    assert c.get(BASE, headers=auth("outsider")).status_code == 404
    weak = c.post(BASE, json=body(), headers=auth("a_owner", aal="aal1"))
    assert weak.status_code == 403 and weak.json()["error"]["code"] == "mfa_required", "creating needs the Owner's second factor"
    assert c.post(f"{BASE}/{RID}/pause", headers=auth("a_admin", aal="aal1")).status_code == 200, "pausing does not"
    fake.calls.clear()
    assert c.post(BASE, json=body()).status_code == 401 and c.get(BASE).status_code == 401 and c.delete(f"{BASE}/{RID}").status_code == 401
    assert fake.calls == [], "a refused caller reached the data layer"


# ------------------------------------------------------------------------------------------------------------------------------------ create
def test_create_sends_the_whole_rule_to_the_database_and_a_retry_answers_200() -> None:
    c, fake = client()
    r = c.post(BASE, json=body(contacts=[{"contact_id": CONTACT, "reference": "Flat 3B"}]), headers=auth("a_owner"))
    assert r.status_code == 201 and r.json()["created"] is True and r.json()["reminder"]["id"] == RID
    args = fake.calls[-1][1]
    assert args["p_tenant_id"] == str(TENANT_A.id) and args["p_reminder_id"] == RID and args["p_channel"] == "whatsapp" and args["p_repeat_unit"] == "month" and args["p_repeat_every"] == 1
    assert args["p_anchor_date"] == "2027-01-05" and args["p_steps"] == [{"offset_days": -3, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}]
    assert args["p_contacts"] == [{"contact_id": CONTACT, "reference": "Flat 3B"}] and args["p_wa_template_id"] == TPL
    fake.replay = True
    again = c.post(BASE, json=body(), headers=auth("a_owner"))
    assert again.status_code == 200 and again.json()["created"] is False


def test_create_without_an_id_makes_one_and_a_call_task_needs_no_template() -> None:
    c, fake = client()
    b = body(channel="call", wa_template_id=None, steps=[{"offset_days": 0, "time": "10:00"}])
    del b["id"]
    assert c.post(BASE, json=b, headers=auth("a_owner")).status_code == 201
    args = fake.calls[-1][1]
    assert uuid.UUID(args["p_reminder_id"]) and args["p_wa_template_id"] is None and args["p_channel"] == "call"


@pytest.mark.parametrize(
    "bad",
    [
        {"channel": "sms"}, {"language": "fr"}, {"name": ""}, {"message_text": "short"}, {"steps": []},
        {"steps": [{"offset_days": 0, "time": "10:00"}] * 4}, {"steps": [{"offset_days": -61, "time": "10:00"}]}, {"steps": [{"offset_days": 0, "time": "25:00"}]},
        {"contacts": []}, {"contacts": [{"contact_id": "not-a-uuid"}]}, {"contacts": [{"contact_id": CONTACT, "reference": "bad <b>"}]},
        {"repeat": {"unit": "day", "every": 1, "anchor_date": "2027-01-05"}}, {"repeat": {"unit": "month", "every": 0, "anchor_date": "2027-01-05"}},
        {"repeat": {"unit": "month", "every": 25, "anchor_date": "2027-01-05"}}, {"repeat": {"unit": "month", "every": 1, "anchor_date": "soon"}},
        {"amount_paise": 500}, {"approved": True},
    ],
)  # fmt: skip
def test_a_bad_request_is_a_422_and_never_reaches_the_database(bad: dict[str, Any]) -> None:
    c, fake = client()
    assert c.post(BASE, json=body(**bad), headers=auth("a_owner")).status_code == 422
    assert fake.calls == []


def test_not_ready_is_a_422_with_a_closed_reason_and_a_fixed_sentence() -> None:
    c, fake = client()
    for reason, text in NOT_READY_TEXT.items():
        err = ReminderNotReadyError("SM803")
        err.detail = reason
        fake.refuse = err
        r = c.post(BASE, json=body(), headers=auth("a_owner"))
        assert r.status_code == 422, reason
        e = r.json()["error"]
        assert e["code"] == "reminder_not_ready" and e["reason"] == reason and e["message"] == text
    odd = ReminderNotReadyError("SM803")
    odd.detail = "something the API does not know; the database's text is never echoed"
    fake.refuse = odd
    e = c.post(BASE, json=body(), headers=auth("a_owner")).json()["error"]
    assert e["code"] == "reminder_not_ready" and "reason" not in e and "database" not in e["message"]


def test_a_money_or_promise_word_is_refused_with_the_reason_text_words() -> None:
    assert "money" in NOT_READY_TEXT["text_words"] and "amount" in NOT_READY_TEXT["amount_not_allowed"]


# ------------------------------------------------------------------------------------------------------------------------------------ read, pause, resume, delete
def test_list_filters_pages_and_the_detail_has_the_next_three_dates() -> None:
    c, fake = client()
    r = c.get(BASE, params={"status": "paused", "limit": 2}, headers=auth("a_sales"))
    assert r.status_code == 200 and len(r.json()["items"]) == 2 and r.json()["next_cursor"] is not None
    assert fake.calls[-1][1]["status"] == "paused" and fake.calls[-1][1]["limit"] == 2
    cursor = r.json()["next_cursor"]
    assert c.get(BASE, params={"after": cursor, "limit": 5}, headers=auth("a_owner")).status_code == 200 and fake.calls[-1][1]["after"] is not None
    assert c.get(BASE, params={"limit": 5}, headers=auth("a_owner")).json()["next_cursor"] is None
    for bad in ({"status": "gone"}, {"limit": 0}, {"limit": 101}, {"after": "!!"}):
        assert c.get(BASE, params=bad, headers=auth("a_owner")).status_code == 422, bad
    d = c.get(f"{BASE}/{RID}", headers=auth("a_sales")).json()
    assert d["upcoming"] == ["2027-01-05", "2027-02-05", "2027-03-05"] and d["contacts"] == [{"contact_id": CONTACT, "reference": None, "name": "Asha"}]
    assert "phone" not in str(d).lower() and c.get(f"{BASE}/not-an-id", headers=auth("a_owner")).status_code == 404


def test_pause_resume_and_delete_move_the_rule_and_report_the_campaigns_that_followed() -> None:
    c, fake = client()
    for verb, url, want in (("post", f"{BASE}/{RID}/pause", "paused"), ("post", f"{BASE}/{RID}/resume", "active"), ("delete", f"{BASE}/{RID}", "deleted")):
        r = getattr(c, verb)(url, headers=auth("a_owner"))
        assert r.status_code == 200 and r.json()["reminder"]["status"] == want and r.json()["campaigns_moved"] == 1, url
    assert [name for name, _ in fake.calls] == ["pause", "resume", "delete"]
    assert c.post(f"{BASE}/not-an-id/pause", headers=auth("a_owner")).status_code == 404


def test_a_deleted_reminder_refuses_a_move_with_a_fixed_sentence() -> None:
    c, fake = client()
    fake.refuse = ReminderStateError("SM801")
    for r in (c.post(f"{BASE}/{RID}/resume", headers=auth("a_owner")), c.post(BASE, json=body(), headers=auth("a_owner"))):
        assert r.status_code == 409 and r.json()["error"]["code"] == "reminder_state" and r.json()["error"]["message"] == "The reminder is not in a state that allows this."


# ------------------------------------------------------------------------------------------------------------------------------------ the worker
class FakeRpc:
    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def object(self, token: str, function: str, args: dict[str, Any]) -> Any:
        self.calls.append((token, function, args))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_the_runner_asks_the_database_once_and_logs_counts_only(caplog: pytest.LogCaptureFixture) -> None:
    rpc = FakeRpc({"created": 2, "skipped": 1, "off": 0, "errors": 0})
    caplog.set_level(logging.INFO)
    assert RecurringRunner(rpc).run("tok") == {"created": 2, "skipped": 1, "off": 0, "errors": 0}  # type: ignore[arg-type]
    assert rpc.calls == [("tok", "scheduler_recurring_run", {"p_limit": 100})]
    assert "2 made" in caplog.text and "Monthly" not in caplog.text


def test_the_runner_refuses_an_answer_it_does_not_understand() -> None:
    with pytest.raises(UpstreamError):
        RecurringRunner(FakeRpc({"created": "many"})).run("tok")  # type: ignore[arg-type]


class Session:
    def token(self) -> str:
        return "tok"

    def invalidate(self) -> None:
        self.invalidated = True


def test_the_worker_runs_the_pass_before_the_tick_and_a_crash_never_fails_the_tick(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    from app.scheduler.worker import Worker

    order: list[str] = []

    class Pass:
        def run(self, token: str) -> None:
            order.append("recurring")
            raise RuntimeError("boom Asha 9876543210")

    def fake_tick(*a: Any, **k: Any) -> str:
        order.append("tick")
        return "ticked"

    monkeypatch.setattr("app.scheduler.worker.run_tick", fake_tick)
    caplog.set_level(logging.ERROR)
    assert Worker(object(), object(), Session(), recurring=Pass()).tick_once() == "ticked"  # type: ignore[arg-type, comparison-overlap]
    assert order == ["recurring", "tick"] and "RuntimeError" in caplog.text and "Asha" not in caplog.text and "9876543210" not in caplog.text


def test_a_refused_token_in_the_pass_makes_the_worker_sign_in_again(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.scheduler.worker import Worker

    class Pass:
        def run(self, token: str) -> None:
            raise TokenRejected("401")

    monkeypatch.setattr("app.scheduler.worker.run_tick", lambda *a, **k: "ticked")
    session = Session()
    assert Worker(object(), object(), session, recurring=Pass()).tick_once() is None  # type: ignore[arg-type]
    assert session.invalidated is True


def test_the_worker_without_the_pass_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.scheduler.worker import Worker

    monkeypatch.setattr("app.scheduler.worker.run_tick", lambda *a, **k: "ticked")
    assert Worker(object(), object(), Session()).tick_once() == "ticked"  # type: ignore[arg-type, comparison-overlap]
