"""The launch switch (14 Dec 2026, migration 998070): the public read answers only open or not, cached for 15 seconds and never open by guess; the owner's status carries a pre-flight of green / amber / red checks
computed from real state; the button needs the typed word and a reason; every routes is a 404 while ADMIN_ACTIONS is off. The rules themselves (owner only, typed word, audit) are pgTAP 388."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from app.admin.plus import ConfirmMismatchError, NothingToChangeError
from app.launch import LaunchFacts, LaunchService
from tests.fakes import auth, make_client

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class Rpc:
    """Stands in for the PostgREST client of the service: records the calls and answers from a dict."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.answers: dict[str, Any] = {"launch_state": {"open": False}, "admin_signup_default_plan_get": {"plan": "free_trial", "offered": ["free_trial"]}}
        self.fail: Exception | None = None

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        got = self.answers[function]
        if isinstance(got, Exception):
            raise got
        return got  # type: ignore[no-any-return]

    def close(self) -> None:
        pass


DB = {"open": False, "opened_at": None, "opened_by": None, "closed_at": None, "waitlist_count": 42, "worker_last_tick_at": "2026-12-14T11:59:30+00:00", "worker_interval_seconds": 60, "worker_last_errors": 0,
      "agents_flag": True, "assistant_flag": True, "assistant_open_to_all": False, "assistant_allowed_workspaces": 11, "assistant_runs_last_hour": 3, "assistant_failed_last_hour": 0, "assistant_succeeded_last_day": 9,
      "free_start_paise": 5000, "free_start_daily_cap": 100, "email_only_paise": 3000, "email_only_daily_cap": 50, "phone_required": True, "free_starts_today": 2, "latest_migration": "20261231998070"}
GOOD = LaunchFacts(signup_open=True, phone_sender="whatsapp", pricing_v2=True, billing_provider="cashfree", cashfree_live_ok=False, llm_provider="anthropic", llm_key_present=True, voice_key_present=True,
                   whatsapp_sender="fake", supabase_url="https://x.supabase.test", anon_key="anon")


def service(facts: LaunchFacts = GOOD, settings: dict[str, Any] | None = None) -> tuple[LaunchService, Rpc, Clock]:
    clock = Clock()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=settings if settings is not None else {"disable_signup": False})

    svc = LaunchService("http://rest.test", "anon", facts, probe=httpx.Client(transport=httpx.MockTransport(handler)), clock=clock, now=lambda: NOW)
    rpc = Rpc()
    svc._rpc = rpc  # type: ignore[assignment]
    return svc, rpc, clock


def by_key(checks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {c["key"]: c for c in checks}


def test_the_public_read_is_closed_by_default_cached_fifteen_seconds_and_never_open_by_guess() -> None:
    svc, rpc, clock = service()
    assert svc.public_state() == {"open": False}
    rpc.answers["launch_state"] = {"open": True, "since": "2026-12-15T09:30:00+00:00"}
    assert svc.public_state() == {"open": False}, "cached"
    clock.t += 16
    assert svc.public_state() == {"open": True, "since": "2026-12-15T09:30:00+00:00"}
    rpc.fail = RuntimeError("database down")
    clock.t += 16
    assert svc.public_state()["open"] is True, "the last answer stands while the database cannot be asked"
    fresh, rpc2, _ = service()
    rpc2.fail = RuntimeError("database down")
    assert fresh.public_state() == {"open": False}, "no earlier answer: closed"
    rpc.answers["launch_state"] = {"open": "yes"}
    rpc.fail = None
    clock.t += 16
    assert svc.public_state() == {"open": False}, "only a real true opens"


def test_the_public_route_needs_no_sign_in_and_says_nothing_but_the_state() -> None:
    client, _ = make_client(launch=service()[0])
    r = client.get("/v1/public/launch")
    assert r.status_code == 200 and r.json() == {"open": False} and r.headers["cache-control"] == "public, max-age=15"
    off, _ = make_client()
    assert off.get("/v1/public/launch").status_code == 404


def test_the_preflight_is_computed_from_real_state_and_a_red_one_does_not_block() -> None:
    svc, rpc, _ = service()
    rpc.answers["admin_launch_status"] = DB
    out = svc.status("tok")
    c = by_key(out["preflight"])
    assert out["open"] is False and out["waitlist_count"] == 42
    assert [c[k]["status"] for k in ("api", "worker", "auth_signups", "api_signup", "phone_code", "pricing", "claude", "voice")] == ["green"] * 8
    assert c["assistant"]["status"] == "amber" and "11 workspaces" in c["assistant"]["detail"]
    assert c["payments"]["status"] == "red" and c["payments"]["ok"] is False and "not live" in c["payments"]["detail"] and "billing" not in c
    assert all(x["ok"] for x in out["preflight"] if x["key"] != "payments"), "no other red here (payments are red until a live payment account exists: the web shows a box, the button stays usable)"
    assert c["free_start"]["status"] == "info" and "₹50" in c["free_start"]["detail"] and c["migrations"]["detail"].endswith("20261231998070.")


@pytest.mark.parametrize(("facts", "db", "settings", "key", "status"), [
    (GOOD, {**DB, "worker_last_tick_at": "2026-12-14T11:50:00+00:00"}, None, "worker", "red"),
    (GOOD, {**DB, "worker_last_tick_at": None}, None, "worker", "red"),
    (GOOD, DB, {"disable_signup": True}, "auth_signups", "red"),
    (GOOD, DB, {"nothing": 1}, "auth_signups", "green"),
    (LaunchFacts(**{**GOOD.__dict__, "signup_open": False}), DB, None, "api_signup", "red"),
    (LaunchFacts(**{**GOOD.__dict__, "phone_sender": "none"}), DB, None, "phone_code", "red"),
    (LaunchFacts(**{**GOOD.__dict__, "phone_sender": "fake"}), DB, None, "phone_code", "amber"),
    (LaunchFacts(**{**GOOD.__dict__, "phone_sender": "none"}), {**DB, "phone_required": False}, None, "phone_code", "green"),   # no phone step: no sender is needed (21 Dec 2026)
    (LaunchFacts(**{**GOOD.__dict__, "phone_sender": "none"}), {k: v for k, v in DB.items() if k != "phone_required"}, None, "phone_code", "red"),   # not known: never a green
    (LaunchFacts(**{**GOOD.__dict__, "pricing_v2": False}), DB, None, "pricing", "red"),
    (LaunchFacts(**{**GOOD.__dict__, "llm_key_present": False}), DB, None, "claude", "red"),
    (LaunchFacts(**{**GOOD.__dict__, "voice_key_present": False}), DB, None, "voice", "amber"),
    (LaunchFacts(**{**GOOD.__dict__, "cashfree_live_ok": True}), DB, None, "payments", "green"),
    (LaunchFacts(**{**GOOD.__dict__, "billing_provider": ""}), DB, None, "payments", "red"),
    (GOOD, {**DB, "assistant_flag": False}, None, "assistant", "red"),
    (GOOD, {**DB, "assistant_open_to_all": True}, None, "assistant", "green"),
    (GOOD, {**DB, "assistant_runs_last_hour": 10, "assistant_failed_last_hour": 4}, None, "assistant_health", "red"),
    (GOOD, {**DB, "assistant_succeeded_last_day": 0}, None, "assistant_health", "amber"),
])
def test_each_preflight_check_turns_red_amber_or_green_on_its_own_fact(facts: LaunchFacts, db: dict[str, Any], settings: dict[str, Any] | None, key: str, status: str) -> None:
    svc, rpc, _ = service(facts, settings)
    rpc.answers["admin_launch_status"] = db
    got = by_key(svc.status("tok")["preflight"])[key]
    assert got["status"] == status and got["ok"] is (status != "red")


@pytest.mark.parametrize(("answer", "status", "words"), [
    ({"plan": "free_trial", "offered": []}, "green", "charged"),
    ({"plan": "early_access", "offered": []}, "red", "NEVER be charged"),
    ({"plan": "starter", "offered": []}, "red", "starter"),
    ({"offered": []}, "red", "Could not be read"),
])
def test_a_starting_plan_that_is_never_charged_is_red(answer: dict[str, Any], status: str, words: str) -> None:
    svc, rpc, _ = service()
    rpc.answers["admin_launch_status"] = DB
    rpc.answers["admin_signup_default_plan_get"] = answer
    got = by_key(svc.status("tok")["preflight"])["starting_plan"]
    assert got["status"] == status and got["ok"] is (status != "red") and words in got["detail"]


def test_a_starting_plan_that_cannot_be_read_is_red_and_hides_no_other_check(monkeypatch: pytest.MonkeyPatch) -> None:
    svc, rpc, _ = service()
    rpc.answers["admin_launch_status"] = DB
    real = rpc.object

    def object_(token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        if function == "admin_signup_default_plan_get":
            raise RuntimeError("down")
        return real(token, function, args)

    monkeypatch.setattr(rpc, "object", object_)
    c = by_key(svc.status("tok")["preflight"])
    assert c["starting_plan"]["status"] == "red" and c["api"]["status"] == "green" and c["waitlist"]["status"] == "info"


def test_an_unreadable_login_service_is_amber_not_a_guess() -> None:
    svc, rpc, _ = service(LaunchFacts(**{**GOOD.__dict__, "supabase_url": ""}))
    rpc.answers["admin_launch_status"] = DB
    assert by_key(svc.status("tok")["preflight"])["auth_signups"]["status"] == "amber"


def test_the_button_passes_the_typed_word_and_the_reason_and_answers_the_database_refusals_plainly() -> None:
    svc, rpc, _ = service()
    client, _ = make_client(launch=svc, admin_actions=True)
    rpc.answers["admin_launch_set"] = {"open": True, "assistant_open_to_all": True}
    ok = client.post("/v1/admin/launch/open", headers=auth("a_owner"), json={"confirm": "LAUNCH", "reason": "the muhurtham, 9:30"})
    assert ok.status_code == 200 and rpc.calls[-1] == ("admin_launch_set", {"p_open": True, "p_confirm": "LAUNCH", "p_reason_text": "the muhurtham, 9:30"})
    closed = client.post("/v1/admin/launch/close", headers=auth("a_owner"), json={"confirm": "CLOSE", "reason": "stop for now"})
    assert closed.status_code == 200 and rpc.calls[-1][1]["p_open"] is False
    assert client.post("/v1/admin/launch/open", headers=auth("a_owner"), json={"confirm": "LAUNCH"}).status_code == 422, "a reason is required"
    assert client.post("/v1/admin/launch/open", headers=auth("a_owner"), json={"confirm": "LAUNCH", "reason": "abc", "code": "123456"}).status_code == 422, "no authenticator code in the body: it is asked at sign-in only"
    rpc.answers["admin_launch_set"] = ConfirmMismatchError()
    assert client.post("/v1/admin/launch/open", headers=auth("a_owner"), json={"confirm": "nope", "reason": "abc"}).status_code == 422
    rpc.answers["admin_launch_set"] = NothingToChangeError()
    again = client.post("/v1/admin/launch/open", headers=auth("a_owner"), json={"confirm": "LAUNCH", "reason": "abc"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "already"


def test_the_owners_routes_do_not_exist_while_the_console_buttons_are_off() -> None:
    client, _ = make_client(launch=service()[0], admin_actions=False)
    assert client.get("/v1/admin/launch", headers=auth("a_owner")).status_code == 404
    assert client.post("/v1/admin/launch/open", headers=auth("a_owner"), json={"confirm": "LAUNCH", "reason": "abc"}).status_code == 404


# ------------------------------------------------------------------ the sign-up settings in the console (16 Dec 2026, migration 998260)
SIGNUP = {"phone_required": True, "free_start_paise": 10000, "email_only_paise": 3000, "free_start_daily_cap": 100, "email_only_daily_cap": 50, "free_starts_today": 7}


def test_the_status_carries_the_signup_settings_and_the_owner_changes_them_with_the_typed_word() -> None:
    svc, rpc, _ = service()
    client, _ = make_client(launch=svc, admin_actions=True)
    rpc.answers["admin_launch_status"] = {**DB, **SIGNUP}
    assert client.get("/v1/admin/launch", headers=auth("a_owner")).json()["signup"] == SIGNUP
    rpc.answers["admin_launch_settings_set"] = {**SIGNUP, "phone_required": False, "email_only_daily_cap": 200, "changed": ["email_only_daily_cap", "phone_required"]}
    ok = client.put("/v1/admin/launch/signup-settings", headers=auth("a_owner"), json={"confirm": "LAUNCH-SETTINGS", "reason": "launch day: no phone step", "phone_required": False, "email_only_daily_cap": 200})
    assert ok.status_code == 200 and ok.json()["changed"] == ["email_only_daily_cap", "phone_required"] and ok.json()["signup"]["phone_required"] is False and ok.json()["signup"]["email_only_daily_cap"] == 200
    assert rpc.calls[-1] == ("admin_launch_settings_set", {"p_changes": {"phone_required": False, "email_only_daily_cap": 200}, "p_confirm": "LAUNCH-SETTINGS", "p_reason_text": "launch day: no phone step"}), "only the fields that were sent"


def test_the_signup_settings_refuse_what_the_tables_would_and_what_is_not_theirs() -> None:
    svc, rpc, _ = service()
    client, _ = make_client(launch=svc, admin_actions=True)
    url = "/v1/admin/launch/signup-settings"
    base = {"confirm": "LAUNCH-SETTINGS", "reason": "abc"}
    assert client.put(url, headers=auth("a_owner"), json=base).status_code == 422, "nothing to change"
    for bad in ({"email_only_paise": -1}, {"email_only_daily_cap": 5001}, {"free_start_daily_cap": 100000}, {"email_only_paise": 50001}, {"free_start_paise": 50_001}, {"phone_required": "maybe"}, {"open": True}, {"terms_version": "2027-01"}, {"colour": "red"}):
        assert client.put(url, headers=auth("a_owner"), json={**base, **bad}).status_code == 422, bad
    assert client.put(url, headers=auth("a_owner"), json={"confirm": "LAUNCH-SETTINGS", "phone_required": False}).status_code == 422, "a reason is required"
    assert client.put(url, headers=auth("a_owner")).status_code == 422
    assert client.put(url, json={**base, "phone_required": False}).status_code == 401
    assert not [c for c in rpc.calls if c[0] == "admin_launch_settings_set"], "no refused request reached the database"
    rpc.answers["admin_launch_settings_set"] = ConfirmMismatchError()
    assert client.put(url, headers=auth("a_owner"), json={"confirm": "wrong", "reason": "abc", "phone_required": False}).status_code == 422


def test_the_signup_settings_route_does_not_exist_while_the_console_buttons_are_off() -> None:
    client, _ = make_client(launch=service()[0], admin_actions=False)
    assert client.put("/v1/admin/launch/signup-settings", headers=auth("a_owner"), json={"confirm": "LAUNCH-SETTINGS", "reason": "abc", "phone_required": False}).status_code == 404
