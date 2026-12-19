"""Staff console "Stop and revoke" (PR-7; app/admin/console_stop.py): the switch, the bodies, what each route sends, the hang-up paths (held here, held by another instance, not live, ringing), and the
database's refusals as API errors. The rules themselves (role, reason, typed word, fresh code, the business, never a staff login, one log row) are proved by supabase/tests/database/423_console_stop_revoke.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.admin import console_stop
from app.admin.plus import (
    AdminPlusService,
    ConfirmMismatchError,
    NotAllowedTargetError,
    NothingToChangeError,
)
from app.admin.service import SecondConfirmRequiredError
from app.crm.repository import NotFoundError
from app.telephony.live import LiveCalls
from tests.fakes import auth, make_client

T1 = uuid.UUID(int=1)
CALL = uuid.UUID(int=7)
U1 = uuid.UUID(int=5)
KEY = uuid.UUID(int=9)
OK = {"reason_code": "incident", "reason_text": "The caller asked us to stop the call"}


class FakePlus:
    def __init__(self, answers: dict[str, Any] | None = None, fail: dict[str, Exception] | None = None) -> None:
        self.answers = answers or {}
        self.fail = fail or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if function in self.fail:
            raise self.fail[function]
        got = self.answers.get(function, {"ok": True})
        out: dict[str, Any] = got() if callable(got) else got
        return out


class Line:
    def __init__(self) -> None:
        self.ended: list[str] = []
        self.whispers: list[str] = []

    async def hang_up(self, reason: str) -> None:
        self.ended.append(reason)


def world(repo: FakePlus, *, actions: bool = True, live: LiveCalls | None = None, cross: Any = None) -> Any:
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=False, live_calls=live if live is not None else LiveCalls())  # type: ignore[arg-type]
    if cross is not None:
        object.__setattr__(client.app.state.runtime, "call_commands", cross)  # type: ignore[attr-defined]
    return client


LIVE = {"call_id": str(CALL), "state": "in_progress", "direction": "inbound", "live": True, "answered": True}


def hang_up(client: Any, body: dict[str, Any] | None = None) -> Any:
    return client.post(f"/v1/admin/businesses/{T1}/calls/{CALL}/hang-up", json=body or OK, headers=auth("a_owner"))


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(console_stop, "WAIT_S", 0.3)
    monkeypatch.setattr(console_stop, "POLL_S", 0.01)


def test_the_switch_off_means_the_routes_do_not_exist() -> None:
    repo = FakePlus()
    client = world(repo, actions=False)
    h = auth("a_owner")
    for path in (f"/v1/admin/businesses/{T1}/calls/{CALL}/hang-up", f"/v1/admin/businesses/{T1}/developer/keys/{KEY}/revoke",
                 f"/v1/admin/businesses/{T1}/calendar-feed/{U1}/revoke", f"/v1/admin/businesses/{T1}/people/{U1}/sign-out"):
        assert client.post(path, json={**OK, "confirm": "REVOKE"}, headers=h).status_code == 404, path
    assert repo.calls == []


def test_the_bodies_are_checked_before_the_database() -> None:
    repo = FakePlus()
    client = world(repo)
    h = auth("a_owner")
    for bad in ({"reason_code": "whim", "reason_text": "abc"}, {"reason_code": "incident", "reason_text": "x"}, {**OK, "extra": 1}):
        assert client.post(f"/v1/admin/businesses/{T1}/people/{U1}/sign-out", json=bad, headers=h).status_code == 422
        assert client.post(f"/v1/admin/businesses/{T1}/developer/keys/{KEY}/revoke", json=bad, headers=h).status_code == 422
    assert client.post(f"/v1/admin/businesses/{T1}/developer/keys/not-a-key/revoke", json=OK, headers=h).status_code == 422
    assert repo.calls == []


def test_the_revokes_and_the_sign_out_send_what_the_database_checks() -> None:
    repo = FakePlus({"admin_developer_key_revoke": {"id": str(KEY), "revoked_at": "2026-12-19T10:00:00Z"}, "admin_sessions_end": {"user_id": str(U1), "sessions_ended": 2}})
    client = world(repo)
    h = auth("a_owner")
    r = client.post(f"/v1/admin/businesses/{T1}/developer/keys/{KEY}/revoke", json={**OK, "confirm": "REVOKE"}, headers=h)
    assert r.status_code == 200 and r.json()["revoked_at"]
    assert repo.calls[-1] == ("admin_developer_key_revoke", {"p_tenant_id": str(T1), "p_key_id": str(KEY), "p_reason_code": "incident", "p_reason_text": OK["reason_text"], "p_confirm": "REVOKE"})
    assert client.post(f"/v1/admin/businesses/{T1}/calendar-feed/{U1}/revoke", json={**OK, "confirm": "REVOKE"}, headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_calendar_feed_revoke", {"p_tenant_id": str(T1), "p_user_id": str(U1), "p_reason_code": "incident", "p_reason_text": OK["reason_text"], "p_confirm": "REVOKE"})
    r = client.post(f"/v1/admin/businesses/{T1}/people/{U1}/sign-out", json=OK, headers=h)
    assert r.status_code == 200 and r.json()["sessions_ended"] == 2
    assert repo.calls[-1] == ("admin_sessions_end", {"p_tenant_id": str(T1), "p_user_id": str(U1), "p_reason_code": "incident", "p_reason_text": OK["reason_text"]})


@pytest.mark.parametrize(("exc", "status", "code"), [
    (ConfirmMismatchError("SM901"), 422, "confirm_mismatch"),
    (SecondConfirmRequiredError("SM948"), 403, "second_confirm_required"),
    (NothingToChangeError("SM904"), 409, "already"),
    (NotAllowedTargetError("SM907"), 409, "not_allowed_target"),
    (NotFoundError("23503"), 404, "not_found"),
])
def test_the_database_refusals_become_api_errors(exc: Exception, status: int, code: str) -> None:
    client = world(FakePlus(fail={"admin_developer_key_revoke": exc, "admin_sessions_end": exc}))
    h = auth("a_owner")
    for path in (f"/v1/admin/businesses/{T1}/developer/keys/{KEY}/revoke", f"/v1/admin/businesses/{T1}/people/{U1}/sign-out"):
        r = client.post(path, json={**OK, "confirm": "REVOKE"}, headers=h)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), path


def test_a_call_held_here_is_logged_then_ended_here() -> None:
    live = LiveCalls()
    line = Line()
    live.add(T1, CALL, line)  # type: ignore[arg-type]
    repo = FakePlus({"admin_call_hangup_prepare": LIVE, "admin_call_command_push": {"queued": False, "logged": True}})
    r = hang_up(world(repo, live=live))
    assert r.status_code == 202 and r.json() == {"status": "ending"}
    assert [f for f, _ in repo.calls] == ["admin_call_hangup_prepare", "admin_call_command_push"]
    assert repo.calls[1][1] == {"p_tenant_id": str(T1), "p_call_id": str(CALL), "p_reason_code": "incident", "p_reason_text": OK["reason_text"], "p_held_here": True}
    assert line.ended == ["stopped"]


def test_another_business_s_call_is_not_found_and_never_touched() -> None:
    live = LiveCalls()
    line = Line()
    live.add(uuid.UUID(int=2), CALL, line)  # type: ignore[arg-type]   # the same id on this server belongs to another business
    repo = FakePlus(fail={"admin_call_hangup_prepare": NotFoundError("23503")})
    r = hang_up(world(repo, live=live, cross=object()))
    assert r.status_code == 404
    assert [f for f, _ in repo.calls] == ["admin_call_hangup_prepare"] and line.ended == []


def test_a_call_held_by_another_instance_is_ended_through_the_database() -> None:
    cmd = str(uuid.uuid4())
    states = iter([{"done": False, "ok": False, "known": True}, {"done": True, "ok": True, "known": True}])
    repo = FakePlus({"admin_call_hangup_prepare": LIVE, "admin_call_command_push": {"queued": True, "id": cmd}, "admin_call_command_status": lambda: next(states)})
    r = hang_up(world(repo, cross=object()))
    assert r.status_code == 202
    assert repo.calls[1] == ("admin_call_command_push", {"p_tenant_id": str(T1), "p_call_id": str(CALL), "p_reason_code": "incident", "p_reason_text": OK["reason_text"], "p_held_here": False})
    assert repo.calls[-1] == ("admin_call_command_status", {"p_tenant_id": str(T1), "p_id": cmd})


def test_nobody_answering_in_time_or_a_failed_command_is_call_not_here() -> None:
    slow = FakePlus({"admin_call_hangup_prepare": LIVE, "admin_call_command_push": {"queued": True, "id": str(uuid.uuid4())}, "admin_call_command_status": {"done": False, "ok": False, "known": True}})
    r = hang_up(world(slow, cross=object()))
    assert r.status_code == 409 and r.json()["error"]["code"] == "call_not_here"
    failed = FakePlus({"admin_call_hangup_prepare": LIVE, "admin_call_command_push": {"queued": True, "id": str(uuid.uuid4())}, "admin_call_command_status": {"done": True, "ok": False, "known": True}})
    assert hang_up(world(failed, cross=object())).status_code == 409
    gone = FakePlus({"admin_call_hangup_prepare": LIVE, "admin_call_command_push": {"queued": False, "reason": "not_live"}})
    assert hang_up(world(gone, cross=object())).status_code == 409


@pytest.mark.parametrize("prep", [
    {**LIVE, "live": False, "state": "completed"},                              # ended
    {**LIVE, "state": "ringing", "direction": "outbound", "answered": False},   # our own outgoing call still ringing: not cancelled by staff (the shop's route does it with the shop's access)
])
def test_a_call_that_is_not_live_and_in_progress_is_never_pushed(prep: dict[str, Any]) -> None:
    repo = FakePlus({"admin_call_hangup_prepare": prep})
    r = hang_up(world(repo, cross=object()))
    assert r.status_code == 409 and r.json()["error"]["code"] == "call_not_here"
    assert [f for f, _ in repo.calls] == ["admin_call_hangup_prepare"]   # no log row, no command


def test_one_instance_without_the_command_table_answers_call_not_here_without_a_log_row() -> None:
    repo = FakePlus({"admin_call_hangup_prepare": LIVE})
    r = hang_up(world(repo))
    assert r.status_code == 409
    assert [f for f, _ in repo.calls] == ["admin_call_hangup_prepare"]


def test_a_hang_up_needs_a_reason() -> None:
    repo = FakePlus({"admin_call_hangup_prepare": LIVE})
    assert hang_up(world(repo), {"reason_code": "incident", "reason_text": ""}).status_code == 422
    assert repo.calls == []


def test_the_access_items_need_the_business_access_and_pass_it_on() -> None:
    from app.admin.service import AccessRequiredError

    items = {"developer_keys": [{"id": str(KEY), "name": "Website", "mode": "test", "prefix": "sk_test_abcd", "last4": "wxyz", "created_at": "2026-12-01T10:00:00Z", "last_used_at": None, "revoked_at": None}],
             "calendar_links": [{"user_id": str(U1), "email": "a***@shop.test", "active": True, "created_at": "2026-12-02T10:00:00Z", "last_used_at": None}]}
    acc = uuid.UUID(int=77)
    repo = FakePlus({"admin_business_access_items": items})
    client = world(repo)
    h = auth("a_owner")
    r = client.get(f"/v1/admin/businesses/{T1}/access-items?access_id={acc}", headers=h)
    assert r.status_code == 200 and r.json() == items
    assert repo.calls[-1] == ("admin_business_access_items", {"p_tenant_id": str(T1), "p_access_id": str(acc)})
    assert client.get(f"/v1/admin/businesses/{T1}/access-items", headers=h).status_code == 422   # the access is required
    denied = world(FakePlus(fail={"admin_business_access_items": AccessRequiredError("SM944")}))
    r = denied.get(f"/v1/admin/businesses/{T1}/access-items?access_id={acc}", headers=h)
    assert (r.status_code, r.json()["error"]["code"]) == (403, "access_required")
    assert world(FakePlus(), actions=False).get(f"/v1/admin/businesses/{T1}/access-items?access_id={acc}", headers=h).status_code == 404
