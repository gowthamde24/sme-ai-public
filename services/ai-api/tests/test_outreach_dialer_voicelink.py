"""The worker's automatic call-back of a new lead (16 Dec 2026; OUTREACH_DIALER=voicelink, OUTREACH_DIAL_ROUTE). The worker asks the API to START the call and returns at once; the API runs the SAME PlivoOutbound.place the
Lead Desk uses (so the gate decides every call); the call's row carries the contact and the item; the DATABASE writes the item's result from the row when the call has ended (migration 998330, pgTAP 414). Fakes only:
nothing is dialled, nobody is charged, no network."""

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
CONTACT = uuid.UUID(int=0xC0)
CALL = {"tenant_id": str(TENANT), "item_id": str(ITEM), "phone": PERSON, "language": "en", "lead_id": str(LEAD), "contact_id": str(CONTACT), "owner_kind": "rule"}


class Rpc:
    def __init__(self, ok: bool = True, open_call: Any = False) -> None:
        self.ok, self.open_call = ok, open_call
        self.asked: list[tuple[str, str, dict[str, Any]]] = []

    def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.asked.append((token, name, args))
        if not self.ok:
            raise PermissionError("42501")
        return {"scheduler": True}

    def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
        self.asked.append((token, name, args))
        if isinstance(self.open_call, Exception):
            raise self.open_call
        return self.open_call


def service(out: Any, repo: Any, rpc: Rpc | None = None) -> OutreachDialService:
    return OutreachDialService(rpc or Rpc(), out, repo, make_dialer=lambda token: PlivoDialer(out, repo, lambda: token))  # type: ignore[arg-type]


def client_with(svc: Any) -> Any:
    client, _ = make_client(outreach_dial=svc)
    return client


def test_the_route_is_off_unless_switched_on_and_only_the_scheduler_may_ask() -> None:
    off, _ = make_client()
    assert off.post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner")).status_code == 404
    assert off.post("/v1/internal/outreach/dial", json=CALL).status_code == 404, "off is 404 for everybody, signed in or not (review N1)"
    out, repo, _ = _live()
    refused = client_with(service(out, repo, Rpc(ok=False)))
    assert refused.post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner")).status_code == 403
    assert refused.post("/v1/internal/outreach/dial", json=CALL).status_code == 401
    assert repo.rows == {}, "nothing was begun for a caller who is not the scheduler"
    assert refused.post("/v1/internal/outreach/dial", json={"phone": PERSON}, headers=auth("a_owner")).status_code == 422


def test_a_call_that_passes_the_gate_is_started_at_once_and_its_row_carries_the_contact_and_the_item() -> None:
    """B1 and B2 of the review: the answer does not wait for the call, and the row can be counted by the weekly limit and tied to its item."""
    out, repo, api = _live()
    r = client_with(service(out, repo)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["result"] == "accepted" and body["reason"] is None and uuid.UUID(body["call_id"]) in repo.rows
    assert len(api.placed) == 1 and repo.facts_asked == [(LEAD, PERSON)], "placed once, and the gate read the facts of THIS lead"
    link = repo.rows[uuid.UUID(body["call_id"])]["link"]
    assert link["contact_id"] == CONTACT and link["outreach_item_id"] == ITEM, "the row is tied to the person (weekly limit, already_calling) and to its item (billing once, the sweep)"
    assert link["sandbox"] is False, "a real call in live mode is not a sandbox row (the wallet is charged, the abandoned-call alarm counts it)"


def test_an_item_with_a_call_that_is_not_collected_is_never_dialled_a_second_time() -> None:
    """I4: no second call for the same item."""
    out, repo, api = _live()
    r = client_with(service(out, repo, Rpc(open_call=True))).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.json() == {"result": "already_called", "call_id": None, "reason": "already_called"} and api.placed == [] and repo.rows == {}
    unreadable = client_with(service(out, repo, Rpc(open_call=RuntimeError("down")))).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert unreadable.json()["result"] == "unknown" and api.placed == [], "a guard that cannot be read places nothing"


@pytest.mark.parametrize(("reason", "override"), [
    ("no_consent", {"can_contact": False}), ("suppressed", {"suppressed": True}), ("no_proof_of_request", {"proof": False}), ("weekly_limit", {"weekly_calls": 1, "weekly_limit": 1}),
    ("already_calling", {"active_to_number": 1}), ("outside_hours", {"hours": {"days": [7], "from_minute": 600, "to_minute": 1080}}), ("holiday", {"holidays": ["2026-11-10"]}),
])
def test_every_refusal_of_the_gate_dials_nobody_keeps_its_closed_reason_on_the_row_and_says_which(reason: str, override: dict[str, Any]) -> None:
    out, repo, api = _live(**override)
    r = client_with(service(out, repo)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json() == {"result": "refused", "call_id": None, "reason": reason}
    assert api.placed == [] and [row["refuse_reason"] for row in repo.rows.values()] == [reason]
    assert [row["link"]["outreach_item_id"] for row in repo.rows.values()] == [ITEM], "the refused row names its item too, so the sweep can tell a transient refusal from the lead's own"


def test_the_global_kill_switch_and_a_sandbox_deployment_stop_every_call() -> None:
    out, repo, api = _live()
    out._gate = dataclasses.replace(out._gate, outbound_real=False)   # OUTBOUND_REAL=false
    r = client_with(service(out, repo)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.json()["result"] == "refused" and r.json()["reason"] == "outbound_not_real" and api.placed == []
    out2, repo2, api2 = _live()
    out2._gate = dataclasses.replace(out2._gate, mode="sandbox")   # TELEPHONY_MODE=sandbox: a customer's number is not on the list
    assert client_with(service(out2, repo2)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner")).json()["result"] == "refused" and api2.placed == []


def test_an_error_after_the_provider_may_have_taken_the_call_is_unknown_and_never_a_redial() -> None:
    """I5: nothing after the placing step can make a live call look like a failed one."""
    out, repo, api = _live()
    original = out.place

    def late_failure(*args: Any, **kwargs: Any) -> Any:
        original(*args, **kwargs)
        raise RuntimeError("the database blinked after the provider took the call")

    out.place = late_failure   # type: ignore[method-assign]
    r = client_with(service(out, repo)).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.json() == {"result": "unknown", "call_id": None, "reason": "error"} and len(api.placed) == 1
    assert [row["link"]["outreach_item_id"] for row in repo.rows.values()] == [ITEM], "the row exists and holds the item (the guard stops a second call)"


def test_a_database_that_cannot_be_asked_is_503_not_a_verdict() -> None:
    from app.tenancy.repository import UpstreamError

    class Down(Rpc):
        def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
            raise UpstreamError("503")

    out, repo, api = _live()
    r = client_with(service(out, repo, Down())).post("/v1/internal/outreach/dial", json=CALL, headers=auth("a_owner"))
    assert r.status_code == 503 and api.placed == []


def test_without_a_phone_service_the_answer_is_a_plain_refusal() -> None:
    svc = OutreachDialService(Rpc(), None, None)  # type: ignore[arg-type]
    assert svc.dial("tok", CALL) == {"result": "refused", "call_id": None, "reason": "outbound_not_available"}
    with pytest.raises(NotSchedulerError):
        OutreachDialService(Rpc(ok=False), None, None).check("tok")  # type: ignore[arg-type]


# ----------------------------------------------------------------------------------------------------------------------------------- the worker's side
def remote(handler: Any) -> RemoteDialer:
    d = RemoteDialer("https://api.example.test/", wait_s=10.0, client=httpx.Client(transport=httpx.MockTransport(handler)))
    d.use_token("sched-token")
    return d


def test_the_remote_dialer_sends_the_call_with_the_scheduler_token_and_only_starts_it() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"result": "accepted", "call_id": str(uuid.uuid4()), "reason": None})

    got = remote(handler).dial({**CALL, "extra": "ignored", "campaign": None})
    assert got == DialResult("started")
    assert str(seen[0].url) == "https://api.example.test/v1/internal/outreach/dial" and seen[0].headers["authorization"] == "Bearer sched-token"
    assert set(json.loads(seen[0].content)) == {"tenant_id", "item_id", "phone", "language", "lead_id", "contact_id", "owner_kind"}


@pytest.mark.parametrize("response", [httpx.Response(500), httpx.Response(403), httpx.Response(200, text="not json"), httpx.Response(200, json={"result": "dialled"}), httpx.Response(200, json={}),
                                       httpx.Response(200, json={"result": "refused", "reason": "daily_cap"}), httpx.Response(200, json={"result": "already_called"}), httpx.Response(200, json={"result": "unknown"})])
def test_whatever_the_api_answers_the_worker_posts_no_result_and_never_calls_again(response: httpx.Response) -> None:
    """B1 and I5: after a request the call may already be placed, so no answer, error or timeout may become a failed attempt or a second dial; the database's sweep decides from the call's own row."""
    assert remote(lambda request: response).dial(CALL) == DialResult("started")


def test_a_network_error_or_a_timeout_is_started_not_failed() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    assert remote(boom).dial(CALL) == DialResult("started")

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    assert remote(down).dial(CALL) == DialResult("started")


def settings(**over: Any) -> Any:
    base = {"outreach_dialer": "voicelink", "outreach_api_url": "https://api.example.test", "public_base_url": "https://api.example.test", "outreach_calls_per_run": 2, "outreach_test_dialer": "", "api_env": "production", "telephony_max_call_s": 300}
    return SimpleNamespace(**{**base, **over})


def test_the_worker_builds_the_real_dialer_only_with_the_api_address_and_never_refuses_to_start() -> None:
    assert isinstance(build_dialer(settings()), RemoteDialer)
    assert build_dialer(settings(outreach_api_url="")) is None, "no address: the calls wait"
    assert build_dialer(settings(outreach_api_url="http://insecure.example.test", public_base_url="http://insecure.example.test")) is None
    # the scheduler's token goes only to the API's own host (review N3)
    assert build_dialer(settings(outreach_api_url="https://evil.example.test")) is None, "not the host of PUBLIC_BASE_URL"
    assert build_dialer(settings(public_base_url=None)) is None, "nothing to compare with"
    assert build_dialer(settings(outreach_api_url="https://user:pw@api.example.test")) is None, "no sign-in details in the address"
    assert isinstance(build_dialer(settings(outreach_api_url="https://api.example.test/", public_base_url="https://api.example.test")), RemoteDialer)
    assert build_dialer(settings(outreach_dialer="")) is None


class SweepRepo:
    def __init__(self) -> None:
        self.order: list[str] = []
        self.results: list[str] = []

    def scan(self, token: str, limit: int) -> dict[str, Any]:
        self.order.append("scan")
        return {"added": 0}

    def collect(self, token: str, limit: int) -> dict[str, Any]:
        self.order.append("collect")
        return {"collected": 3, "skipped": 1}

    def run(self, token: str, limit: int) -> dict[str, Any]:
        self.order.append(f"run:{limit}")
        return {"calls": [dict(CALL)], "whatsapp": 0, "paused": 0}

    def result(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, result: str, outcome: Any, minutes: float, stop: bool) -> dict[str, Any]:
        self.results.append(result)
        return {}

    def reminders(self, token: str, limit: int) -> list[Any]:
        return []


def test_the_runner_collects_ended_calls_first_hands_the_dialer_the_token_and_posts_no_result_for_a_started_call() -> None:
    repo, tokens = SweepRepo(), []

    class Started:
        name = "voicelink"

        def use_token(self, token: str) -> None:
            tokens.append(token)

        def dial(self, call: dict[str, Any]) -> DialResult:
            return DialResult("started")

    tally = OutreachRunner(repo, Started(), run_limit=2).run("sched-token")  # type: ignore[arg-type]
    assert repo.order == ["scan", "collect", "run:2"], "the sweep comes before new calls are handed out"
    assert tokens == ["sched-token"] and repo.results == [], "a started call posts no result: the database writes it from the call's row"
    assert (tally.started, tally.collected, tally.calls) == (1, 3, 0)


def test_the_fake_dialer_is_unchanged_it_posts_its_result_and_the_sweep_is_not_asked() -> None:
    repo = SweepRepo()

    class Fake:
        name = "fake"

        def dial(self, call: dict[str, Any]) -> DialResult:
            return DialResult("no_answer", 0.3)

    OutreachRunner(repo, Fake()).run("t")  # type: ignore[arg-type]
    assert repo.order == ["scan", "run:50"] and repo.results == ["no_answer"]
    runner = build_outreach_runner(settings(), "http://x", "k")
    assert runner._run_limit == 2
    assert build_outreach_runner(settings(outreach_dialer="fake", outreach_test_dialer="allowed", api_env="staging"), "http://x", "k")._run_limit == 50


def test_a_collect_that_fails_does_not_stop_the_pass() -> None:
    from app.tenancy.repository import RepositoryError

    class Broken(SweepRepo):
        def collect(self, token: str, limit: int) -> dict[str, Any]:
            raise RepositoryError("db")

    class Started:
        name = "voicelink"

        def dial(self, call: dict[str, Any]) -> DialResult:
            return DialResult("started")

    repo = Broken()
    assert OutreachRunner(repo, Started()).run("t").started == 1  # type: ignore[arg-type]
