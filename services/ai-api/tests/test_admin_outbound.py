"""Staff controls for real outbound calls (docs/contracts/admin-outbound.md; migration 998310): the state, the instant pause and the daily cap. The database decides who may (pgTAP 413); this tests the door and the gate."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from app.admin_outbound.service import OutboundService
from app.telephony import gate
from tests.fakes import auth, make_client

NOW = datetime(2026, 12, 17, 6, 30, tzinfo=UTC)   # 12:00 in India


class Repo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.staff = True
        self.row: dict[str, Any] = {"paused": False, "paused_reason": None, "paused_at": None, "daily_cap_default": 20, "calls_today": {"placed": 3, "refused": 2, "answered": 1},
                                    "refusals_by_reason": {"no_proof_of_request": 2}, "abandoned_rate_24h": 1.5, "complaints_paused_workspaces": 0, "workspaces_with_outbound_on": 1}

    def _need_staff(self) -> None:
        if not self.staff:
            from app.admin.service import NotStaffError

            raise NotStaffError("SM941")

    def state(self, token: str) -> dict[str, Any]:
        self._need_staff()
        return dict(self.row)

    def pause(self, token: str, paused: bool, reason: str, confirm: str | None) -> dict[str, Any]:
        self._need_staff()
        self.calls.append(("pause", (paused, reason, confirm)))
        self.row["paused"] = paused
        return {"paused": paused}

    def limits(self, token: str, daily_cap_default: int | None, reason: str) -> dict[str, Any]:
        self._need_staff()
        self.calls.append(("limits", (daily_cap_default, reason)))
        self.row["daily_cap_default"] = daily_cap_default
        return {"daily_cap_default": daily_cap_default}


def world() -> tuple[Any, Repo]:
    repo = Repo()
    switches = SimpleNamespace(mode="live", live_confirmed=True, outbound=True, outbound_real=False)
    client, _ = make_client(admin_outbound=OutboundService(repo, switches))
    return client, repo


def test_the_state_shows_the_apis_switches_beside_the_pause_the_cap_and_todays_counts() -> None:
    client, _ = world()
    got = client.get("/v1/admin/telephony/outbound", headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["mode"] == "live" and body["live_confirmed"] is True and body["outbound_real"] is False and body["outbound_enabled"] is True
    assert body["paused"] is False and body["daily_cap_default"] == 20 and body["calls_today"] == {"placed": 3, "refused": 2, "answered": 1}
    assert body["refusals_by_reason"] == {"no_proof_of_request": 2} and body["abandoned_rate_24h"] == 1.5
    assert client.get("/v1/admin/telephony/outbound").status_code == 401


def test_an_unreadable_pause_shows_as_paused_never_as_running() -> None:
    client, repo = world()
    repo.row["paused"] = None
    assert client.get("/v1/admin/telephony/outbound", headers=auth("a_owner")).json()["paused"] is True


def test_a_missing_controls_row_shows_as_paused_and_says_so() -> None:
    """Review N4: if the one row of controls is gone, every live call is refused as paused (the gate fails closed) and the console shows that, not a quiet 'running'."""
    client, repo = world()
    repo.row["controls_missing"] = True
    repo.row["paused"] = False
    body = client.get("/v1/admin/telephony/outbound", headers=auth("a_owner")).json()
    assert body["controls_missing"] is True and body["paused"] is True


def test_the_daily_cap_of_the_facts_is_a_number_an_explicit_null_or_the_built_in_default() -> None:
    """Review N7: only an EXPLICIT null (staff chose 'no platform cap') means no cap; a cap that is missing or not a number is the built-in default of 20, never 'unlimited'."""
    from app.telephony.plivo_outbound import DEFAULT_DAILY_CAP, _daily_cap

    assert _daily_cap({"daily_cap": 7}) == 7
    assert _daily_cap({"daily_cap": None}) is None
    assert _daily_cap({}) == DEFAULT_DAILY_CAP == 20, "an old facts function without the key"
    assert _daily_cap({"daily_cap": "ten"}) == DEFAULT_DAILY_CAP
    assert _daily_cap({"daily_cap": True}) == DEFAULT_DAILY_CAP, "a boolean is not a number"


def test_pause_and_the_cap_need_a_reason_and_are_staff_only() -> None:
    client, repo = world()
    ok = client.post("/v1/admin/telephony/outbound/pause", json={"paused": True, "reason": "A complaint came in; looking at it", "confirm": "PAUSE"}, headers=auth("a_owner"))
    assert ok.status_code == 200 and ok.json() == {"paused": True} and repo.calls[-1] == ("pause", (True, "A complaint came in; looking at it", "PAUSE"))
    # 18 Dec 2026 (S14): the typed word is part of the request and must fit the direction
    for word in ("pause", "RESUME", "STOP", ""):
        body = {"paused": True, "reason": "valid reason", "confirm": word}
        assert client.post("/v1/admin/telephony/outbound/pause", json=body, headers=auth("a_owner")).status_code == 422, word
    # for one release the word may be left out (the web of today), so the brake works whichever of web and API is released first
    old = client.post("/v1/admin/telephony/outbound/pause", json={"paused": True, "reason": "today's web, no word"}, headers=auth("a_owner"))
    assert old.status_code == 200 and repo.calls[-1][0] == "pause" and list(repo.calls[-1][1]) == [True, "today's web, no word", None]
    assert client.post("/v1/admin/telephony/outbound/pause", json={"paused": False, "reason": "all clear now", "confirm": "RESUME"}, headers=auth("a_owner")).json() == {"paused": False}
    assert client.post("/v1/admin/telephony/outbound/pause", json={"paused": True, "reason": "x", "confirm": "PAUSE"}, headers=auth("a_owner")).status_code == 422
    assert client.post("/v1/admin/telephony/outbound/pause", json={"paused": "maybe", "reason": "valid reason", "confirm": "PAUSE"}, headers=auth("a_owner")).status_code == 422
    assert client.put("/v1/admin/telephony/outbound/limits", json={"daily_cap_default": 5, "reason": "launch week"}, headers=auth("a_owner")).json() == {"daily_cap_default": 5}
    assert client.put("/v1/admin/telephony/outbound/limits", json={"daily_cap_default": None, "reason": "launch week over"}, headers=auth("a_owner")).json() == {"daily_cap_default": None}
    for bad in (0, -1, 10001):
        assert client.put("/v1/admin/telephony/outbound/limits", json={"daily_cap_default": bad, "reason": "valid reason"}, headers=auth("a_owner")).status_code == 422, bad
    repo.staff = False
    assert client.get("/v1/admin/telephony/outbound", headers=auth("a_owner")).status_code == 403
    assert client.post("/v1/admin/telephony/outbound/pause", json={"paused": False, "reason": "valid reason", "confirm": "RESUME"}, headers=auth("a_owner")).status_code == 403
    assert client.post("/v1/admin/telephony/outbound/pause", json={"paused": True, "reason": "valid reason", "confirm": "PAUSE"}).status_code == 401


# ---------------------------------------------------------------------------------------------------------------------------------- the gate
LIVE = gate.Settings(mode="live", live_confirmed=True, outbound=True, outbound_real=True)


def facts(**over: Any) -> gate.OutboundFacts:
    base: dict[str, Any] = dict(number="+919876543210", purpose="sales_followup", now=NOW, hours=gate.Hours(days=range(1, 8), from_minute=0, to_minute=1440), approval="standing_rule", approval_valid=True,
                                can_contact=True, dnd="no", proof_of_request=True, enquiry_age_days=1.0, own_number_verified=True, usage_ack=True, say_ai=False, opening_line="Hello", allowed_purposes=("sales_followup",))
    base.update(over)
    return gate.OutboundFacts(**base)


def reason(f: gate.OutboundFacts, settings: gate.Settings = LIVE) -> str | None:
    d = gate.check_outbound(settings, f)
    return d.reason if isinstance(d, gate.Refused) else None


def test_the_staff_pause_refuses_every_live_outbound_call_with_its_own_word_and_never_touches_sandbox() -> None:
    assert reason(facts()) is None
    assert reason(facts(platform_paused=True)) == "outbound_paused_by_staff"
    sandbox = gate.Settings(mode="sandbox", sandbox_numbers=frozenset({"+919876543210"}), outbound=True)
    assert reason(facts(platform_paused=True), sandbox) != "outbound_paused_by_staff", "the pause is for real calls; a test call to the owner's own phone is not one"
    assert "outbound_paused_by_staff" in gate.REASONS


def test_the_daily_cap_of_the_platform_refuses_when_the_workspace_has_placed_that_many() -> None:
    assert reason(facts(daily_cap=20, calls_today=19)) is None
    assert reason(facts(daily_cap=20, calls_today=20)) == "daily_cap"
    assert reason(facts(daily_cap=None, calls_today=500)) is None, "no cap set: the platform does not limit"


def test_the_database_call_uses_the_three_argument_function_only_when_the_word_is_sent() -> None:
    from app.admin_outbound.service import PostgrestOutboundRepository

    class Rpc:
        def __init__(self) -> None:
            self.sent: list[dict[str, Any]] = []

        def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
            self.sent.append({"function": function, **args})
            return {"paused": args["p_paused"]}

    repo = PostgrestOutboundRepository("http://rest", "anon")
    rpc = Rpc()
    repo._rpc = rpc  # type: ignore[assignment]
    repo.pause("tok", True, "a complaint came in", "PAUSE")
    repo.pause("tok", False, "all clear", None)
    assert rpc.sent == [{"function": "admin_outbound_pause", "p_paused": True, "p_reason": "a complaint came in", "p_confirm": "PAUSE"},
                        {"function": "admin_outbound_pause", "p_paused": False, "p_reason": "all clear"}]
