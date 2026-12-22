"""Admin console buttons and analysis (ADMIN_ACTIONS, ADMIN_ANALYSIS): both off = 404, bodies checked, the database's coded refusals as API errors, the CSV defused, health words, usage texts, the viewer's overview frame.
The rules themselves (role, second factor, typed confirmation, audit) are proved by the database tests (supabase/tests/database/380_console_actions.test.sql, 381_console_analysis.test.sql)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.admin.plus import (
    AdminPlusService,
    ConfirmMismatchError,
    DemoWorkspaceError,
    LastOwnerError,
    NoEmailError,
    NoLoginYetError,
    NotAllowedTargetError,
    NothingToChangeError,
    PromoExistsError,
    RealDataOpenError,
)
from app.admin.service import AdminService, ReasonRequiredError, SecondConfirmRequiredError
from tests.fakes import auth, make_client

T1 = uuid.UUID(int=1)
U1 = uuid.UUID(int=5)
OK = {"reason_code": "customer_asked", "reason_text": "The owner asked us on the phone"}


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.answer: dict[str, Any] = {"ok": True}

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        return self.answer


def world(fail: Exception | None = None, *, actions: bool = True, analysis: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=analysis)  # type: ignore[arg-type]
    return client, repo


def test_both_switches_off_means_the_routes_do_not_exist() -> None:
    client, repo = world(actions=False, analysis=False)
    h = auth("a_owner")
    for method, path in (("get", f"/v1/admin/businesses/{T1}/controls"), ("post", f"/v1/admin/businesses/{T1}/archive"), ("get", "/v1/admin/staff"), ("get", "/v1/admin/analysis/signups"),
                         ("get", "/v1/admin/analysis/health"), ("get", "/v1/admin/usage/daily"), ("get", "/v1/admin/analysis/support"), ("get", "/v1/admin/analysis/funnel")):
        assert getattr(client, method)(path, headers=h, **({"json": {**OK, "confirm": "x"}} if method == "post" else {})).status_code == 404, path
    assert repo.calls == []
    only_analysis, _ = world(actions=False)
    assert only_analysis.get("/v1/admin/staff", headers=h).status_code == 404   # one switch does not open the other
    only_actions, _ = world(analysis=False)
    assert only_actions.get("/v1/admin/analysis/health", headers=h).status_code == 404


def test_the_buttons_send_what_the_database_checks() -> None:
    client, repo = world()
    h = auth("a_owner")
    body = {**OK, "exempt": True, "confirm": "Sri Lakshmi Sarees"}
    assert client.post(f"/v1/admin/businesses/{T1}/billing-exempt", json=body, headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_business_billing_exempt", {"p_tenant_id": str(T1), "p_exempt": True, "p_reason_code": "customer_asked", "p_reason_text": OK["reason_text"], "p_confirm": "Sri Lakshmi Sarees"})
    # limits: only the keys that are sent change; null clears
    assert client.put(f"/v1/admin/businesses/{T1}/limits", json={**OK, "call_minutes": 500, "lines": None}, headers=h).status_code == 200
    assert repo.calls[-1][1]["p_set"] == {"call_minutes": 500, "lines": None}
    for bad in ({**OK, "lines": 1}, {**OK, "call_minutes": -1}, {**OK, "lead_finder_per_month": 5000}, {**OK, "call_minutes": 5, "extra": 1}, {"reason_code": "whim", "reason_text": "abc", "lines": 5}):
        assert client.put(f"/v1/admin/businesses/{T1}/limits", json=bad, headers=h).status_code == 422
    assert client.post("/v1/admin/settings/number-rent", json={**OK, "on": True, "confirm": "RENT"}, headers=h).status_code == 200
    assert str(repo.calls[-1][0]) == "admin_number_rent_set"
    assert client.post(f"/v1/admin/businesses/{T1}/archive", json={**OK, "confirm": "x"}, headers=h).status_code == 200
    assert repo.calls[-1][1]["p_archive"] is True
    assert client.post(f"/v1/admin/businesses/{T1}/restore", json=OK, headers=h).status_code == 200
    assert repo.calls[-1][1]["p_archive"] is False
    refs = {"erasure_ref": "adr:0014", "hosting_ref": "host:eu1", "dpdp_review_ref": "dpdp:2026-12", "restore_drill_ref": "drill:11-dec"}
    assert client.post(f"/v1/admin/businesses/{T1}/real-data", json={**OK, "on": True, "confirm": "x", **refs}, headers=h).status_code == 200
    assert repo.calls[-1][1]["p_dpdp_review_ref"] == "dpdp:2026-12"
    assert client.post(f"/v1/admin/businesses/{T1}/people/{U1}/reset-two-step", json={**OK, "confirm": "RESET"}, headers=h).status_code == 200
    assert repo.calls[-1][1]["p_user_id"] == str(U1)
    gone = client.post(f"/v1/admin/early-access-requests/{U1}/delete", json={**OK, "confirm": "DELETE"}, headers=h)
    assert gone.status_code == 204 and gone.content == b""
    assert client.post(f"/v1/admin/early-access-requests/{U1}/status", json={"status": "reached"}, headers=h).status_code == 200
    assert client.post(f"/v1/admin/early-access-requests/{U1}/status", json={"status": "won"}, headers=h).status_code == 422
    assert client.get("/v1/admin/staff", headers=h).status_code == 200
    assert client.post("/v1/admin/staff/invite", json={**OK, "email": "ravi@stack19.com", "name": "Ravi Kumar", "role": "viewer"}, headers=h).status_code == 201
    assert client.post("/v1/admin/staff/invite", json={**OK, "email": "ravi@stack19.com", "name": "Ravi Kumar", "role": "owner"}, headers=h).status_code == 422   # an owner is made in the terminal
    assert client.post("/v1/admin/staff/invite", json={**OK, "email": "not-an-address", "name": "Ravi Kumar", "role": "viewer"}, headers=h).status_code == 422
    assert client.post(f"/v1/admin/staff/{U1}/remove", json={**OK, "confirm": "Ravi Kumar"}, headers=h).status_code == 204
    for path in (f"/v1/admin/businesses/{T1}/archive", f"/v1/admin/businesses/{T1}/billing-exempt"):
        assert client.post(path, json={"reason_code": "other", "reason_text": "ab", "exempt": True}, headers=h).status_code == 422   # words are always needed


@pytest.mark.parametrize(
    ("err", "status", "code"),
    [
        (SecondConfirmRequiredError("SM948"), 403, "second_confirm_required"),
        (ReasonRequiredError("SM946"), 422, "reason_required"),
        (ConfirmMismatchError("SM901"), 422, "confirm_mismatch"),
        (LastOwnerError("SM902"), 409, "last_owner"),
        (NoLoginYetError("SM903"), 409, "no_login_yet"),
        (NothingToChangeError("SM904"), 409, "already"),
        (RealDataOpenError("SM905"), 409, "real_data_open"),
        (DemoWorkspaceError("SM906"), 409, "demo_workspace"),
        (NotAllowedTargetError("SM907"), 409, "not_allowed_target"),
    ],
)
def test_the_databases_refusals_become_clear_api_errors(err: Exception, status: int, code: str) -> None:
    client, _ = world(err)
    got = client.post(f"/v1/admin/businesses/{T1}/archive", json={**OK, "confirm": "x"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (status, code)


def test_the_analysis_pages_default_to_thirty_days_and_add_words() -> None:
    client, repo = world()
    h = auth("a_owner")
    repo.answer = {"by_day": [{"day": "2026-12-01", "calls": 2, "minutes": 3.5, "cost_paise": 1250, "providers": [{"provider": "cartesia", "cost_paise": 1250}]}],
                   "per_minute": {"rate_paise": 500, "minutes": 3.5, "cost_paise": 357, "margin_paise": 143}, "calls_by_business": []}
    got = client.get("/v1/admin/usage/daily?from=2026-12-01&to=2026-12-02", headers=h).json()
    assert got["by_day"][0]["cost_text"] == "₹12.50" and got["by_day"][0]["providers"][0]["cost_text"] == "₹12.50" and got["per_minute"]["rate_text"] == "₹5" and got["per_minute"]["margin_text"] == "₹1.43"
    assert repo.calls[-1] == ("admin_usage_daily", {"p_from": "2026-12-01", "p_to": "2026-12-02"})
    repo.answer = {"items": []}
    client.get("/v1/admin/analysis/signups", headers=h)
    args = repo.calls[-1][1]
    assert (__import__("datetime").date.fromisoformat(args["p_to"]) - __import__("datetime").date.fromisoformat(args["p_from"])).days == 29
    repo.answer = {"quiet_7d": [{"tenant_id": str(T1), "name": "A", "kind": "quiet", "value": 7, "since": "2026-12-02T10:00:00+00:00"}],
                   "low_credit": [{"tenant_id": str(T1), "name": "B", "kind": "low_credit", "value": 4000, "since": None}],
                   "paused": [{"tenant_id": str(T1), "name": "C", "kind": "paused", "value": 1, "since": "2026-12-05T10:00:00+00:00"}],
                   "failed_payments": [{"tenant_id": str(T1), "name": "D", "kind": "failed_payment", "value": 2, "since": "2026-12-09T10:00:00+00:00"}]}
    health = client.get("/v1/admin/analysis/health", headers=h).json()
    assert health["quiet_7d"][0]["detail_text"] == "No calls since 2 Dec" and health["low_credit"][0]["detail_text"] == "₹40 left"
    assert health["paused"][0]["detail_text"] == "Paused by support since 5 Dec" and health["failed_payments"][0]["detail_text"] == "2 failed charges in 30 days"


def test_the_signups_csv_has_no_contact_columns_and_defuses_formulas() -> None:
    client, repo = world()
    repo.answer = {"items": [{"id": "1", "created_at": "2026-12-10T10:00:00+00:00", "name": "=cmd|' /C calc'!A0", "business_type": "textiles", "city": "Guntur", "language": "te", "source": None, "ad_tick": True, "status": "new", "reached": "unknown", "set_up": False}]}
    got = client.get("/v1/admin/analysis/signups.csv?from=2026-12-01&to=2026-12-12", headers=auth("a_owner"))
    assert got.status_code == 200 and got.headers["content-type"].startswith("text/csv")
    header, line = got.text.splitlines()[:2]
    assert header == "id,created_at,name,business_type,city,language,source,ad_tick,status,reached,set_up"
    assert "phone" not in header and "email" not in header
    assert line.split(",")[2].startswith("\"'=")   # defused


def test_a_viewer_gets_the_frame_of_the_overview_and_nothing_else() -> None:
    class Repo:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def me(self, token: str) -> dict[str, Any]:
            self.calls.append("me")
            return {"staff_id": str(uuid.UUID(int=9)), "name": "Vee Viewer", "role": "viewer", "second_factor": True, "session_idle_limit_minutes": 30}

        def overview(self, token: str) -> dict[str, Any]:
            raise AssertionError("a viewer must never reach the overview function")

    repo = Repo()
    client, _ = make_client(admin=AdminService(repo))  # type: ignore[arg-type]
    got = client.get("/v1/admin/overview", headers=auth("a_owner"))
    assert got.status_code == 200
    body = got.json()
    assert body["role"] == "viewer" and body["kpis"] is None and body["health"] is None and body["businesses"] == [] and body["support_queue"] is None and body["costs_this_month"] is None
    assert body["badges"] == {"businesses": 0, "support_open": 0, "health_issues": 0, "compliance_open": 0, "alerts_open": 0, "worker_stopped": False}


class Inbox(FakePlus):
    """Answers the three calls of a reply the way the database does."""

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail and function == "admin_inbox_reply_start":
            raise self.fail
        if function == "admin_inbox_reply_start":
            return {"reply_id": str(uuid.UUID(int=77)), "to": "visitor@example.test", "reference": "TQ-0000000A", "subject": "Stored subject", "body": "Stored body"}
        if function == "admin_inbox_reply_done":
            return {"reply_id": args["p_reply_id"], "delivered": args["p_sent"]}
        return {"request": {"id": args.get("p_id")}, "replies": [], "notes": []}


class Recorder:
    """A sender that records what it was asked to send (its name is not "fake": the stand-in is never marked delivered)."""

    name = "recorder"

    def __init__(self) -> None:
        self.sent: list[Any] = []

    def send(self, message: Any) -> bool:
        self.sent.append(message)
        return True


def inbox_world(fail: Exception | None = None, sender: Any = "default") -> tuple[Any, Inbox, Any]:
    repo = Inbox(fail)
    mail = Recorder() if sender == "default" else sender
    client, _ = make_client(admin_plus=AdminPlusService(repo, mail), admin_actions=True)  # type: ignore[arg-type]
    return client, repo, mail


def test_a_reply_is_saved_then_sent_then_marked_and_nothing_personal_is_logged_or_returned() -> None:
    client, repo, mail = inbox_world()
    h = auth("a_owner")
    got = client.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": "About your question", "body": "Hello, we can help."}, headers=h)
    assert got.status_code == 201
    assert [c[0] for c in repo.calls] == ["admin_inbox_reply_start", "admin_inbox_reply_done", "admin_contact_get"]
    assert repo.calls[1][1]["p_sent"] is True
    assert len(mail.sent) == 1 and mail.sent[0].to == "visitor@example.test" and mail.sent[0].subject == "Stored subject" and mail.sent[0].body.startswith("Stored body")
    assert "visitor@example.test" not in got.text   # the address is never in an answer
    for bad in ({"subject": "ab", "body": "x"}, {"subject": "About it", "body": ""}, {"subject": "About it", "body": "x", "extra": 1}):
        assert client.post(f"/v1/admin/contact-requests/{T1}/reply", json=bad, headers=h).status_code == 422


def test_a_reply_that_could_not_be_sent_is_kept_and_says_so() -> None:
    class Down:
        name = "down"

        def send(self, message: Any) -> bool:
            return False

    client, repo, _ = inbox_world(sender=Down())
    assert client.post(f"/v1/admin/early-access-requests/{T1}/reply", json={"subject": "Hello there", "body": "hi"}, headers=auth("a_owner")).status_code == 201
    assert repo.calls[1] == ("admin_inbox_reply_done", {"p_reply_id": str(uuid.UUID(int=77)), "p_sent": False})
    no_mail, repo2, _ = inbox_world(sender=None)
    assert no_mail.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": "Hello there", "body": "hi"}, headers=auth("a_owner")).status_code == 201
    assert repo2.calls[1][1]["p_sent"] is False   # no sender: saved, not sent


def test_only_a_phone_means_no_email() -> None:
    client, _, mail = inbox_world(NoEmailError("SM908"))
    got = client.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": "Hello there", "body": "hi"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (409, "no_email") and mail.sent == []


def test_the_inbox_routes_follow_the_switch_and_the_list_is_richer_with_it() -> None:
    client, repo, _ = inbox_world()
    h = auth("a_owner")
    assert client.get("/v1/admin/early-access-inbox?status=reached", headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_early_access_inbox", {"p_status": "reached", "p_limit": 50, "p_before_at": None, "p_before_id": None})
    assert client.get("/v1/admin/early-access-inbox?status=won", headers=h).status_code == 422
    assert client.post(f"/v1/admin/contact-requests/{T1}/close", json={"note": "answered by phone"}, headers=h).status_code == 200
    assert client.post(f"/v1/admin/contact-requests/{T1}/close", json={"note": ""}, headers=h).status_code == 422
    assert client.post(f"/v1/admin/contact-requests/{T1}/reopen", headers=h).status_code == 200
    assert client.post(f"/v1/admin/contact-requests/{T1}/notes", json={"body": "called, no answer"}, headers=h).status_code == 201
    assert client.post(f"/v1/admin/contact-requests/{T1}/ticket", json={"tenant_id": str(U1)}, headers=h).status_code == 201
    assert repo.calls[-1] == ("admin_contact_to_ticket", {"p_id": str(T1), "p_tenant_id": str(U1)})
    assert client.get(f"/v1/admin/early-access-requests/{T1}", headers=h).status_code == 200
    assert client.post(f"/v1/admin/early-access-requests/{T1}/notes", json={"body": "asked for Telugu"}, headers=h).status_code == 201
    off, _, _ = inbox_world()
    off_client, _ = make_client(admin_plus=AdminPlusService(FakePlus()), admin_actions=False)  # type: ignore[arg-type]
    for method, path in (("get", f"/v1/admin/contact-requests/{T1}"), ("get", "/v1/admin/early-access-inbox"), ("get", f"/v1/admin/early-access-requests/{T1}")):
        assert getattr(off_client, method)(path, headers=h).status_code == 404, path
    assert off is not None


def test_a_reply_sends_what_was_stored_never_marks_the_stand_in_delivered_and_never_stays_queued() -> None:
    from app.billing.mail import FakeEmailSender

    client, repo, mail = inbox_world()
    h = auth("a_owner")
    assert client.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": "About it", "body": "Hello"}, headers=h).status_code == 201
    assert mail.sent[0].subject == "Stored subject" and mail.sent[0].body.startswith("Stored body")   # the database's text, trimmed there
    for bad in ("About\nBcc: x@example.test", "About\rit"):
        assert client.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": bad, "body": "x"}, headers=h).status_code == 422
    stand_in = FakeEmailSender()
    c2, r2, _ = inbox_world(sender=stand_in)
    assert c2.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": "About it", "body": "Hello"}, headers=h).status_code == 201
    assert stand_in.sent == [] and r2.calls[1][1]["p_sent"] is False   # the stand-in sends nothing and says so

    class Crash:
        name = "crash"

        def send(self, message: Any) -> bool:
            raise RuntimeError("boom")

    c3, r3, _ = inbox_world(sender=Crash())
    assert c3.post(f"/v1/admin/contact-requests/{T1}/reply", json={"subject": "About it", "body": "Hello"}, headers=h).status_code == 201
    assert r3.calls[1][0] == "admin_inbox_reply_done" and r3.calls[1][1]["p_sent"] is False   # marked failed, not left "being sent"


def test_a_page_marker_is_a_time_and_a_key() -> None:
    client, repo, _ = inbox_world()
    h = auth("a_owner")
    assert client.get("/v1/admin/early-access-inbox?before_at=2026-12-12T10:00:00Z", headers=h).status_code == 422
    assert client.get("/v1/admin/early-access-inbox?before_at=yesterday&before_id=" + str(T1), headers=h).status_code == 422
    assert client.get("/v1/admin/early-access-inbox?before_at=2026-12-12T10:00:00Z&before_id=" + str(T1), headers=h).status_code == 200
    assert repo.calls[-1][1]["p_before_id"] == str(T1)


def test_the_business_pages_pass_the_access_and_add_money_words() -> None:
    client, repo = world()
    h = auth("a_owner")
    acc = uuid.UUID(int=99)
    repo.answer = {"items": [{"id": str(T1), "cost_paise": 63}], "next": {"before_at": "2026-12-12T10:00:00+00:00", "before_id": str(T1)}}
    got = client.get(f"/v1/admin/businesses/{T1}/calls?access_id={acc}&limit=2&state=failed&direction=inbound", headers=h).json()
    assert got["items"][0]["cost_text"] == "₹0.63"
    name, args = repo.calls[-1]
    assert name == "admin_business_calls" and args["p_access_id"] == str(acc) and args["p_limit"] == 2 and args["p_state"] == "failed" and args["p_direction"] == "inbound"
    assert client.get(f"/v1/admin/businesses/{T1}/calls", headers=h).status_code == 422   # an access is needed
    assert client.get(f"/v1/admin/businesses/{T1}/calls?access_id={acc}&state=x;drop", headers=h).status_code == 422
    assert client.get(f"/v1/admin/businesses/{T1}/calls?access_id={acc}&before_at=2026-12-12T10:00:00Z", headers=h).status_code == 422   # a marker is both parts
    repo.answer = {"id": str(T1), "cost_paise": 0}
    assert client.get(f"/v1/admin/businesses/{T1}/calls/{U1}?access_id={acc}", headers=h).json()["cost_text"] == "₹0"
    repo.answer = {"answering": False, "verdict_text": "x", "checks": [], "last_failures": [{"id": str(T1), "cost_paise": 100}]}
    assert client.get(f"/v1/admin/businesses/{T1}/diagnosis?access_id={acc}", headers=h).json()["last_failures"][0]["cost_text"] == "₹1"
    repo.answer = {"business": {}, "health": {}, "checklist": [], "counts": {}, "controls": {}}
    assert client.get(f"/v1/admin/businesses/{T1}/profile360?access_id={acc}", headers=h).status_code == 200
    repo.answer = {"items": [{"kind": "invoice", "amount_paise": 118000}, {"kind": "call"}], "next": None}
    tl = client.get(f"/v1/admin/businesses/{T1}/timeline?access_id={acc}&limit=5", headers=h).json()
    assert tl["items"][0]["amount_text"] == "₹1,180" and "amount_text" not in tl["items"][1]
    off, _ = world(actions=False)
    assert off.get(f"/v1/admin/businesses/{T1}/diagnosis?access_id={acc}", headers=h).status_code == 404


def test_a_ticket_thread_carries_the_deadline_and_the_reason_to_open_the_business_with() -> None:
    from app.admin.service import TicketThreadOut

    t = TicketThreadOut.model_validate({"id": str(T1), "tenant_id": str(U1), "business_name": "Sri Lakshmi", "subject": "Printer question", "channel": "phone", "priority": "urgent", "status": "open",
                                        "created_at": "2026-12-13T01:00:00+00:00", "last_message_at": "2026-12-13T01:00:00+00:00", "waiting_minutes": 5, "assignee": None,
                                        "respond_by": "2026-12-13T02:00:00+00:00", "respond_in_minutes": -3, "messages": []})
    out = t.model_dump(mode="json")
    assert out["respond_in_minutes"] == -3 and out["reason_prefill"] == {"reason_code": "support_ticket", "reason_text": "Ticket: Printer question"}
    old = TicketThreadOut.model_validate({**{k: v for k, v in out.items() if k not in ("respond_by", "respond_in_minutes", "reason_prefill")}})
    assert old.respond_by is None and old.respond_in_minutes is None   # an older database answers without them


def test_staff_notices_are_counts_only_sent_once_and_retried_when_they_fail() -> None:
    from app.billing.mail import FakeEmailSender
    from app.ops.staff_notices import StaffNotices

    class Rpc:
        def __init__(self) -> None:
            self.marked: list[tuple[str, list[str]]] = []

        def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
            if function == "scheduler_staff_notice_due":
                return {"new_ids": [str(T1), str(U1)], "new_urgent": 1, "new_total": 2, "risk_ids": [str(T1)], "risk_late": 0, "risk_total": 1}
            return {"emails": ["owner@example.test"]}

        def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
            self.marked.append((args["p_kind"], args["p_ids"]))
            return 1

    rpc, mail = Rpc(), FakeEmailSender()
    assert StaffNotices(rpc, mail).run("tok") == 2
    assert [m[0] for m in rpc.marked] == ["new", "risk"]
    assert [m.subject for m in mail.sent] == ["[Stack19] 2 new requests (urgent)", "[Stack19] Answer soon: 1 request due"]
    assert all("owner@example.test" == m.to and "Ravi" not in m.body for m in mail.sent)

    class Down:
        name = "down"

        def send(self, message: Any) -> bool:
            return False

    again = Rpc()
    assert StaffNotices(again, Down()).run("tok") == 0 and again.marked == []   # not sent: not marked, so the next tick tries again


def test_the_overview_badges_count_the_alerts_nobody_acknowledged_and_never_fail_for_it() -> None:
    from app.admin.service import AdminService
    from app.tenancy.repository import RepositoryError

    class Repo:
        def __init__(self, alerts: Any) -> None:
            self.alerts = alerts

        def me(self, token: str) -> dict[str, Any]:
            return {"staff_id": str(uuid.UUID(int=9)), "name": "Sia", "role": "owner", "second_factor": True, "session_idle_limit_minutes": 30}

        def alerts_list(self, token: str, include_acknowledged: bool) -> dict[str, Any]:
            if isinstance(self.alerts, Exception):
                raise self.alerts
            return {"items": self.alerts}

    assert AdminService(Repo([{"acknowledged": False}, {"acknowledged": True}, {"acknowledged": False}]))._alerts_read("t") == (2, None)  # type: ignore[arg-type]
    assert AdminService(Repo(RepositoryError("x")))._alerts_read("t") == (0, None)  # type: ignore[arg-type]


def test_a_stopped_worker_stays_on_the_top_bar_even_when_its_alert_was_acknowledged() -> None:
    """16 Dec 2026: the worker cannot warn about its own death, so the Overview says it: badges.worker_stopped and a health component `worker` (down)."""
    from app.admin.service import AdminService

    stale = {"kind": "worker_stale", "acknowledged": True, "detail": "The worker last reported 42 minutes ago (it reports every 60 seconds)."}

    class Repo:
        def me(self, token: str) -> dict[str, Any]:
            return {"staff_id": str(uuid.UUID(int=9)), "name": "Sia", "role": "owner", "second_factor": True, "session_idle_limit_minutes": 30}

        def alerts_list(self, token: str, include_acknowledged: bool) -> dict[str, Any]:
            return {"items": [stale, {"kind": "quiet_line", "acknowledged": False}]}

    svc = AdminService(Repo())  # type: ignore[arg-type]
    open_n, found = svc._alerts_read("t")
    assert open_n == 1 and found is stale


def test_promo_codes_staff_routes_pass_the_words_and_turn_the_database_refusals_into_plain_answers() -> None:
    """14 Dec 2026 (migration 998060): list, make, pause or resume and read the redemptions of promo codes. The roles, the audit and the limits are the database's (pgTAP 387)."""
    client, repo = world()
    h = auth("a_owner")
    repo.answer = {"items": []}
    assert client.get("/v1/admin/promo-codes", headers=h).json() == {"items": []}
    made = client.post("/v1/admin/promo-codes", headers=h, json={"code": "reel1", "credit_rupees": 50, "max_redemptions": 100, "note": "for the diwali reel", "valid_until": "2026-12-31T18:29:00Z"})
    assert made.status_code == 201
    fn, args = repo.calls[-1]
    assert fn == "admin_promo_create" and args["p_credit_paise"] == 5000 and args["p_code"] == "reel1" and args["p_max_redemptions"] == 100 and args["p_valid_until"].startswith("2026-12-31T18:29") and args["p_reason_code"] == "other"
    assert client.post("/v1/admin/promo-codes", headers=h, json={"credit_rupees": 0, "max_redemptions": 1, "note": "zero rupees"}).status_code == 422
    assert client.post("/v1/admin/promo-codes", headers=h, json={"code": "bad code", "credit_rupees": 5, "max_redemptions": 1, "note": "a space in it"}).status_code == 422
    assert client.post("/v1/admin/promo-codes", headers=h, json={"credit_rupees": 5, "max_redemptions": 1, "note": "x", "surprise": 1}).status_code == 422
    paused = client.post("/v1/admin/promo-codes/REEL1/status", headers=h, json={**OK, "status": "paused"})
    assert paused.status_code == 200 and repo.calls[-1] == ("admin_promo_set_status", {"p_code": "REEL1", "p_status": "paused", "p_reason_code": "customer_asked", "p_reason_text": "The owner asked us on the phone"})
    red = client.get("/v1/admin/promo-codes/REEL1/redemptions", headers=h)
    assert red.status_code == 200 and [c[0] for c in repo.calls][-1] == "admin_promo_redemptions"
    assert client.get("/v1/admin/promo-codes/no/redemptions", headers=h).status_code == 422, "a code is 4 to 20 letters and digits"
    taken, _ = world(PromoExistsError())
    r = taken.post("/v1/admin/promo-codes", headers=h, json={"code": "REEL1", "credit_rupees": 5, "max_redemptions": 1, "note": "taken already"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "promo_exists"
    off, _ = world(actions=False)
    assert off.get("/v1/admin/promo-codes", headers=h).status_code == 404, "ADMIN_ACTIONS off: the routes do not exist"


def test_the_business_settings_page_needs_the_access_and_passes_it() -> None:
    client, repo = world()
    h = auth("a_owner")
    acc = uuid.UUID(int=98)
    repo.answer = {"account": {}, "privacy": {}, "assistant": {}, "calling": {}, "whatsapp": {}, "team": {}, "numbers": {}, "verification": None, "billing": {}, "sources": {}}
    got = client.get(f"/v1/admin/businesses/{T1}/settings?access_id={acc}", headers=h)
    assert got.status_code == 200 and set(got.json()) >= {"account", "numbers", "verification"}
    assert repo.calls[-1] == ("admin_business_settings", {"p_tenant_id": str(T1), "p_access_id": str(acc)})
    assert client.get(f"/v1/admin/businesses/{T1}/settings", headers=h).status_code == 422   # an access is needed
    off, _ = world(actions=False)
    assert off.get(f"/v1/admin/businesses/{T1}/settings?access_id={acc}", headers=h).status_code == 404


def test_the_platform_settings_show_only_allow_listed_api_switches_and_the_version_check() -> None:
    from types import SimpleNamespace

    from app.admin.plus import api_flags
    settings = SimpleNamespace(telephony_mode="live", phone_picker=True, number_finisher=False, voicelink_renewals="off", outreach_dialer="https://dialer.example/secret-token",
                               whatsapp_access_token="EAAGsecret", voicelink_password="pw", speech_provider="https://not-a-word.example", crm_push="on")
    flags = api_flags(settings)
    assert flags == {"telephony_mode": "live", "phone_picker": True, "crm_push": "on"}, "only names on the list, strings only as closed words; the worker's own switches are not shown from here"
    repo = FakePlus(None)
    client, _ = make_client(admin_plus=AdminPlusService(repo, flags=flags, versions={"terms": "2026-10-01", "privacy": "2026-12-02"}), admin_actions=True, admin_analysis=True)  # type: ignore[arg-type]
    repo.answer = {"flags": {"outbox_enabled": True}, "signup": {"terms_version": "2026-10-01", "privacy_version": "2026-11-01"}, "prices": {"plans": []}}
    d = client.get("/v1/admin/platform/settings", headers=auth("a_owner")).json()
    assert d["api_flags"] == flags and "EAAG" not in str(d) and "secret-token" not in str(d)
    assert d["versions"]["terms"] == {"api": "2026-10-01", "database": "2026-10-01", "mismatch": False}
    assert d["versions"]["privacy"]["mismatch"] is True
    assert repo.calls[-1] == ("admin_platform_settings", {})


def test_the_picker_and_the_whatsapp_brake_pass_their_word_and_reason() -> None:
    client, repo = world()
    h = auth("a_owner")
    repo.answer = {"enabled": True, "daily_cap": 5, "today": 1}
    body = {"enabled": True, "daily_cap": 5, "reason_code": "other", "reason_text": "Opening the picker for launch day", "confirm": "PICKER"}
    assert client.post("/v1/admin/settings/picker", json=body, headers=h).json()["today"] == 1
    assert repo.calls[-1] == ("admin_picker_set", {"p_enabled": True, "p_daily_cap": 5, "p_reason_code": "other", "p_reason_text": "Opening the picker for launch day", "p_confirm": "PICKER"})
    for bad in ({"daily_cap": 0}, {"daily_cap": 51}, {"reason_text": "x"}, {"extra": 1}):
        assert client.post("/v1/admin/settings/picker", json={**body, **bad}, headers=h).status_code == 422, bad
    repo.answer = {"enabled": False}
    stop = {"enabled": False, "reason_code": "incident", "reason_text": "Meta quality warning on the platform number", "confirm": "WHATSAPP-OFF"}
    assert client.post("/v1/admin/settings/whatsapp-outbox", json=stop, headers=h).json() == {"enabled": False}
    assert repo.calls[-1] == ("admin_outbox_set", {"p_enabled": False, "p_reason_code": "incident", "p_reason_text": "Meta quality warning on the platform number", "p_confirm": "WHATSAPP-OFF"})
    off, _ = world(actions=False)
    assert off.post("/v1/admin/settings/picker", json=body, headers=h).status_code == 404


def test_the_number_tools_pass_number_state_and_word_and_map_no_evidence() -> None:
    from app.admin.plus import NoCallEvidenceError
    client, repo = world()
    h = auth("a_owner")
    repo.answer = {"last4": "0517", "state": "retry"}
    body = {"number": "+919429390517", "state": "retry", "reason_code": "support_ticket", "reason_text": "Set-up stuck after the shop wrote in"}
    assert client.post(f"/v1/admin/businesses/{T1}/numbers/state", json=body, headers=h).json()["state"] == "retry"
    assert repo.calls[-1] == ("admin_number_state_set", {"p_tenant_id": str(T1), "p_number": "+919429390517", "p_state": "retry", "p_reason_code": "support_ticket",
                                                         "p_reason_text": "Set-up stuck after the shop wrote in", "p_confirm": None})
    for bad in ({"number": "9429390517"}, {"state": "attach"}, {"reason_text": "x"}):
        assert client.post(f"/v1/admin/businesses/{T1}/numbers/state", json={**body, **bad}, headers=h).status_code == 422, bad
    refused, _ = world(NoCallEvidenceError("SM964"))
    r = refused.post(f"/v1/admin/businesses/{T1}/numbers/state", json={**body, "state": "ready", "confirm": "READY"}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_call_evidence"
    repo.answer = {"state": "in_progress"}
    assert client.post(f"/v1/admin/businesses/{T1}/verification/reset", json={"to": "in_progress", "reason_code": "customer_asked", "reason_text": "PAN step stuck, shop asked"}, headers=h).status_code == 200
    name, args = repo.calls[-1]
    assert str(name) == "admin_kyc_reset" and args["p_to"] == "in_progress"
    assert client.post(f"/v1/admin/businesses/{T1}/verification/reset", json={"to": "verified", "reason_code": "customer_asked", "reason_text": "no such move"}, headers=h).status_code == 422
    repo.answer = {"last4": "0517", "renews": False}
    stop = {"number": "+919429390517", "renew": False, "reason_code": "billing_dispute", "reason_text": "The shop disputes the second month", "confirm": "STOP"}
    assert client.post(f"/v1/admin/businesses/{T1}/numbers/renewal", json=stop, headers=h).json()["renews"] is False
    name, args = repo.calls[-1]
    assert str(name) == "admin_number_renewal_set" and str(args["p_renew"]) == "False" and args["p_confirm"] == "STOP"


def test_support_adds_a_do_not_call_number_with_the_key_made_like_the_shops_own() -> None:
    from app.suppression import keys as suppression_keys
    from tests.suppression_fakes import RING
    repo = FakePlus(None)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=True, admin_analysis=True, key_ring=RING)  # type: ignore[arg-type]
    h = auth("a_owner")
    repo.answer = {"id": str(U1), "state": "active", "reason": "stack19_complaint"}
    body = {"phone": "+91 98765 43210", "reason_code": "support_ticket", "reason_text": "The person complained to us about calls", "confirm": "DO-NOT-CALL"}
    got = client.post(f"/v1/admin/businesses/{T1}/do-not-call", json=body, headers=h)
    assert got.status_code == 200 and got.json()["reason"] == "stack19_complaint"
    name, args = repo.calls[-1]
    assert str(name) == "admin_do_not_call_add" and args["p_confirm"] == "DO-NOT-CALL"
    assert args["p_keys"] == {"version": RING.current.version, "phone": RING.key_for(suppression_keys.PHONE, "+91 98765 43210")}, "the same key as the shop's own add"
    assert client.post(f"/v1/admin/businesses/{T1}/do-not-call", json={**body, "phone": "call me"}, headers=h).status_code == 422
    no_ring, _ = make_client(admin_plus=AdminPlusService(FakePlus(None)), admin_actions=True, admin_analysis=True)  # type: ignore[arg-type]
    assert no_ring.post(f"/v1/admin/businesses/{T1}/do-not-call", json=body, headers=h).status_code == 503


def test_the_number_tools_take_the_row_id_or_the_number_never_both() -> None:
    """PR-5 (18 Dec 2026): the support view shows only the last four digits, so a tool may be given the row id instead; the database says whose row it is."""
    client, repo = world()
    h = auth("a_owner")
    rid = uuid.UUID(int=4242)
    base = {"state": "retry", "reason_code": "support_ticket", "reason_text": "Set-up stuck after the shop wrote in"}
    for bad in ({}, {"number": "+919429390517", "id": str(rid)}, {"id": "not-a-uuid"}):
        assert client.post(f"/v1/admin/businesses/{T1}/numbers/state", json={**base, **bad}, headers=h).status_code == 422, bad
    repo.answer = {"number": "+919429390517", "last4": "0517", "state": "retry"}
    assert client.post(f"/v1/admin/businesses/{T1}/numbers/state", json={**base, "id": str(rid)}, headers=h).status_code == 200
    assert [c[0] for c in repo.calls[-2:]] == ["admin_number_of", "admin_number_state_set"]
    assert repo.calls[-2][1] == {"p_tenant_id": str(T1), "p_id": str(rid)} and repo.calls[-1][1]["p_number"] == "+919429390517"
    repo.answer = {"number": None}
    r = client.post(f"/v1/admin/businesses/{T1}/numbers/state", json={**base, "id": str(rid)}, headers=h)
    assert r.status_code == 404 and r.json()["error"]["code"] == "number_not_found", "another business's (or an unknown) id"
    assert repo.calls[-1][0] == "admin_number_of", "nothing is changed for an id that is not this business's"
    repo.answer = {"number": "+919429390517", "last4": "0517", "renews": False}
    stop = {"id": str(rid), "renew": False, "reason_code": "billing_dispute", "reason_text": "The shop disputes the second month", "confirm": "STOP"}
    assert client.post(f"/v1/admin/businesses/{T1}/numbers/renewal", json=stop, headers=h).status_code == 200
    assert repo.calls[-1][0] == "admin_number_renewal_set" and repo.calls[-1][1]["p_number"] == "+919429390517"
