"""The worker's automatic call-back of a new lead (16 Dec 2026; OUTREACH_DIALER=voicelink, OUTREACH_DIAL_ROUTE). The worker asks the API; the API runs the SAME PlivoDialer/PlivoOutbound.place the Lead Desk uses, so the
gate decides every call. Fakes only: nothing is dialled, nobody is charged, no network."""

# ruff: noqa: E501

from __future__ import annotations

import dataclasses
import json
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.outreach.dial_service import NotSchedulerError, OutreachDialService
from app.outreach.remote_dialer import RemoteDialer
from app.outreach.runner import DialResult, OutreachRunner
from app.outreach.wiring import build_dialer, build_outreach_runner
from app.telephony.plivo_outbound import PlivoDialer
from tests.fakes import auth, make_client
from tests.test_pl_outbound import LEAD, PERSON, TENANT, _live

ITEM = uuid.UUID(int=0xCAFE)
CALL = {"tenant_id": str(TENANT), "item_id": str(ITEM), "phone": PERSON, "language": "en", "lead_id": str(LEAD), "owner_kind": "rule"}


class Rpc:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.asked: list[tuple[str, str]] = []

    def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.asked.append((token, name))
        if not self.ok:
            raise PermissionError("42501")
        return {"scheduler": True}


def service(out: Any, repo: Any, rpc: Rpc | None = None, ends: dict[str, Any] | None = None) -> OutreachDialService:
    def make(token: str) -> PlivoDialer:
        now = [0.0]

        def sleep(seconds: float) -> None:
            now[0] += seconds
            for row in repo.rows:
                if repo.rows[row]["state"] in ("queued", "ringing") and ends is not None:
                    repo.rows[row].update(ends)

        return PlivoDialer(out, repo, lambda: token, max_wait_s=20.0, poll_s=2.0, sleep=sleep, clock=lambda: now[0])

    return OutreachDialService(rpc or Rpc(), out, repo, make_dialer=make)  # type: ignore[arg-type]


def client_with(svc: Any) -> Any:
    client, _ = make_client(outreach_dial=svc)
    return client


def test_the_route_is_off_unless_switched_on_and_only_the_scheduler_may_ask() -> None:
    off, _ = make_client()
    assert off.post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner")).status_code == 404
    out, repo, _ = _live()
    refused = client_with(service(out, repo, Rpc(ok=False)))
    assert refused.post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner")).status_code == 403
    assert refused.post("/v1/internal/outreach/dial", json=CALL).status_code == 401
    assert repo.rows == {}, "nothing was begun for a caller who is not the scheduler"
    assert refused.post("/v1/internal/outreach/dial", json={"phone": PERSON}, headers=auth("a_owner")).status_code == 422


def test_a_call_that_passes_the_gate_is_placed_through_the_same_placer_and_its_result_comes_back() -> None:
    out, repo, api = _live()
    svc = service(out, repo, ends={"state": "completed", "duration_s": 90, "outcome": "positive", "category": "interested", "captured": {"budget": "50 lakh"}})
    r = client_with(svc).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json() == {"result": "connected", "minutes": 1.5, "outcome": {"outcome": "positive", "category": "interested", "captured": {"budget": "50 lakh"}}, "stop": False, "reason": None}
    assert len(api.placed) == 1 and repo.facts_asked == [(LEAD, PERSON)], "placed once, and the gate read the facts of THIS lead"


@pytest.mark.parametrize(("reason", "override"), [
    ("no_consent", {"can_contact": False}), ("suppressed", {"suppressed": True}), ("no_proof_of_request", {"proof": False}), ("weekly_limit", {"weekly_calls": 1, "weekly_limit": 1}),
    ("already_calling", {"active_to_number": 1}), ("outside_hours", {"hours": {"days": [7], "from_minute": 600, "to_minute": 1080}}), ("holiday", {"holidays": ["2026-11-10"]}),
])
def test_every_refusal_of_the_gate_is_a_failed_call_that_dials_nobody_and_keeps_its_closed_reason(reason: str, override: dict[str, Any]) -> None:
    out, repo, api = _live(**override)
    r = client_with(service(out, repo)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["result"] == "failed" and r.json()["outcome"] is None
    assert api.placed == [] and [row["refuse_reason"] for row in repo.rows.values()] == [reason]


def test_the_global_kill_switch_and_a_sandbox_deployment_stop_every_call() -> None:
    out, repo, api = _live()
    out._gate = dataclasses.replace(out._gate, outbound_real=False)   # OUTBOUND_REAL=false
    r = client_with(service(out, repo)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.json()["result"] == "failed" and api.placed == [] and [row["refuse_reason"] for row in repo.rows.values()] == ["outbound_not_real"]
    out2, repo2, api2 = _live()
    out2._gate = dataclasses.replace(out2._gate, mode="sandbox")   # TELEPHONY_MODE=sandbox: a customer's number is not on the list
    assert client_with(service(out2, repo2)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner")).json()["result"] == "failed" and api2.placed == []


def test_without_a_phone_service_the_answer_is_a_plain_failure() -> None:
    svc = OutreachDialService(Rpc(), None, None)  # type: ignore[arg-type]
    assert svc.dial("tok", CALL)["result"] == "failed" and svc.dial("tok", CALL)["reason"] == "outbound_not_available"
    with pytest.raises(NotSchedulerError):
        OutreachDialService(Rpc(ok=False), None, None).check("tok")  # type: ignore[arg-type]


# ----------------------------------------------------------------------------------------------------------------------------------- the worker's side
def remote(handler: Any) -> RemoteDialer:
    d = RemoteDialer("https://api.example.test/", wait_s=10.0, client=httpx.Client(transport=httpx.MockTransport(handler)))
    d.use_token("sched-token")
    return d


def test_the_remote_dialer_sends_the_call_with_the_scheduler_token_and_reads_the_answer() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"result": "connected", "minutes": 2.0, "outcome": {"category": "interested"}, "stop": False, "reason": None})

    got = remote(handler).dial({**CALL, "extra": "ignored", "campaign": None})
    assert got == DialResult("connected", 2.0, {"category": "interested"}, False)
    assert str(seen[0].url) == "https://api.example.test/v1/internal/outreach/dial" and seen[0].headers["authorization"] == "Bearer sched-token"
    assert set(json.loads(seen[0].content)) == {"tenant_id", "item_id", "phone", "language", "lead_id", "owner_kind"}


@pytest.mark.parametrize("response", [httpx.Response(500), httpx.Response(403), httpx.Response(200, text="not json"), httpx.Response(200, json={"result": "dialled"}), httpx.Response(200, json={})])
def test_any_failure_of_the_api_is_a_failed_call_never_an_exception(response: httpx.Response) -> None:
    assert remote(lambda request: response).dial(CALL) == DialResult("failed")


def test_a_network_error_is_a_failed_call() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    assert remote(boom).dial(CALL) == DialResult("failed")


def settings(**over: Any) -> Any:
    base = {"outreach_dialer": "voicelink", "outreach_api_url": "https://api.example.test", "outreach_calls_per_run": 2, "outreach_test_dialer": "", "api_env": "production", "telephony_max_call_s": 300}
    return SimpleNamespace(**{**base, **over})


def test_the_worker_builds_the_real_dialer_only_with_the_api_address_and_never_refuses_to_start() -> None:
    assert isinstance(build_dialer(settings()), RemoteDialer)
    assert build_dialer(settings(outreach_api_url="")) is None, "no address: the calls wait"
    assert build_dialer(settings(outreach_api_url="http://insecure.example.test")) is None
    assert build_dialer(settings(outreach_dialer="")) is None


def test_the_runner_hands_the_dialer_the_scheduler_token_and_takes_few_items_per_pass_for_the_real_dialer() -> None:
    asked: list[int] = []
    tokens: list[str] = []

    class Repo:
        def scan(self, token: str, limit: int) -> dict[str, Any]:
            return {"added": 0}

        def run(self, token: str, limit: int) -> dict[str, Any]:
            asked.append(limit)
            return {"calls": [dict(CALL)], "whatsapp": 0, "paused": 0}

        def result(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, result: str, outcome: Any, minutes: float, stop: bool) -> dict[str, Any]:
            return {}

        def reminders(self, token: str, limit: int) -> list[Any]:
            return []

    class Dialer:
        def use_token(self, token: str) -> None:
            tokens.append(token)

        def dial(self, call: dict[str, Any]) -> DialResult:
            return DialResult("no_answer")

    tally = OutreachRunner(Repo(), Dialer(), run_limit=2).run("sched-token")  # type: ignore[arg-type]
    assert asked == [2] and tokens == ["sched-token"] and tally.calls == 1
    assert OutreachRunner(Repo(), Dialer()).run("t") and asked[-1] == 50, "the default batch is unchanged"  # type: ignore[arg-type]
    runner = build_outreach_runner(settings(), "http://x", "k")
    assert runner._run_limit == 2
    assert build_outreach_runner(settings(outreach_dialer="fake", outreach_test_dialer="allowed", api_env="staging"), "http://x", "k")._run_limit == 50
