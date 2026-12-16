"""Which identity calls the database's money functions (27 Nov 2026): they answer only the billing server account. Reads keep the caller's own token; with no server account nothing is sent."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.billing.errors import NotSupportedError
from app.pricing.service import PostgrestPricingRepository
from app.scheduler.session import SignInError

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
MONEY: list[tuple[str, Callable[[PostgrestPricingRepository], Any]]] = [
    ("pricing_subscribe", lambda r: r.subscribe("user-token", TENANT, "payg", "monthly", "fake", None, "pay_1")),
    ("pricing_change_apply", lambda r: r.change_apply("user-token", TENANT, "payg", "monthly", "chg_1")),
    ("pricing_order_create", lambda r: r.order_create("user-token", TENANT, "order_1", "topup", 10000, None, None)),
    ("pricing_order_settle", lambda r: r.order_settle("user-token", TENANT, "order_1", "pay_1")),
    ("pricing_order_note_method", lambda r: r.order_note_method("user-token", TENANT, "order_1", "upi")),
]
READS: list[tuple[str, Callable[[PostgrestPricingRepository], Any]]] = [
    ("signup_trial_claim", lambda r: r.free_start("user-token", TENANT)),   # the free start is the sign-up claim, as the caller (16 Dec 2026)
    ("pricing_balance", lambda r: r.balance("user-token", TENANT)),
    ("pricing_change_quote", lambda r: r.change_quote("user-token", TENANT, "payg", "monthly")),
    ("pricing_cancel", lambda r: r.cancel("user-token", TENANT)),
    ("pricing_order_failed", lambda r: r.order_failed("user-token", "order_1", "dismissed")),
]


def _repo(server_token: Callable[[], str] | None) -> tuple[PostgrestPricingRepository, list[tuple[str, str]]]:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path.rsplit("/", 1)[1], request.headers["authorization"]))
        return httpx.Response(200, content=json.dumps({"ok": True}).encode(), headers={"content-type": "application/json"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://db.test/rest/v1")
    return PostgrestPricingRepository("http://db.test/rest/v1", "anon", client=client, server_token=server_token), seen


@pytest.mark.parametrize(("rpc", "call"), MONEY, ids=[m[0] for m in MONEY])
def test_a_money_function_is_called_as_the_server_account(rpc: str, call: Callable[[PostgrestPricingRepository], Any]) -> None:
    repo, seen = _repo(lambda: "server-token")
    call(repo)
    assert seen == [(rpc, "Bearer server-token")]


@pytest.mark.parametrize(("rpc", "call"), READS, ids=[m[0] for m in READS])
def test_the_others_keep_the_callers_own_token(rpc: str, call: Callable[[PostgrestPricingRepository], Any]) -> None:
    repo, seen = _repo(lambda: "server-token")
    call(repo)
    assert seen == [(rpc, "Bearer user-token")]


@pytest.mark.parametrize(("rpc", "call"), MONEY, ids=[m[0] for m in MONEY])
def test_with_no_server_account_nothing_is_sent(rpc: str, call: Callable[[PostgrestPricingRepository], Any]) -> None:
    def broken() -> str:
        raise SignInError("no")

    for server_token in (None, broken):
        repo, seen = _repo(server_token)
        with pytest.raises(NotSupportedError):
            call(repo)
        assert seen == []


def test_a_channel_result_is_reported_by_a_server_identity_only() -> None:
    from app.extra_lines.service import PostgrestLinesRepository

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["authorization"])
        return httpx.Response(200, content=b'{"ok": true}', headers={"content-type": "application/json"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://db.test/rest/v1")
    api = PostgrestLinesRepository("http://db.test/rest/v1", "anon", client=client, server_token=lambda: "server-token", from_request=True)
    api.channel_result("user-token", TENANT, True, "order_1")
    worker = PostgrestLinesRepository("http://db.test/rest/v1", "anon", client=client)
    worker.channel_result("scheduler-token", TENANT, True, "order_1")
    assert seen == ["Bearer server-token", "Bearer scheduler-token"]
    assert api.can_report() and worker.can_report()
    assert not PostgrestLinesRepository("http://db.test/rest/v1", "anon", client=client, from_request=True).can_report()


def _recording(seen: list[tuple[str, str, dict[str, Any]]]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path.rsplit("/", 1)[1], request.headers["authorization"], json.loads(request.content or b"{}")))
        return httpx.Response(200, content=b'{"ok": true}', headers={"content-type": "application/json"})

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://db.test/rest/v1")


def test_a_phone_check_is_opened_by_the_server_for_the_signed_in_person() -> None:
    from app.errors import ApiError
    from app.rpc_base import RpcClient
    from app.signup.service import SignupRepository

    seen: list[tuple[str, str, dict[str, Any]]] = []
    rpc = RpcClient("http://db.test/rest/v1", "anon", {}, client=_recording(seen))
    person = uuid.UUID("22222222-2222-4222-8222-222222222222")
    SignupRepository("http://db.test/rest/v1", "anon", rpc=rpc, server_token=lambda: "server-token").phone_start(person, "a" * 64, "b" * 64, None)
    assert [(s[0], s[1], s[2]["p_user"]) for s in seen] == [("signup_phone_start_for", "Bearer server-token", str(person))]
    with pytest.raises(ApiError) as refused:
        SignupRepository("http://db.test/rest/v1", "anon", rpc=rpc).phone_start(person, "a" * 64, "b" * 64, None)
    assert refused.value.status_code == 503 and len(seen) == 1


def test_the_end_of_a_number_purchase_is_reported_by_the_server() -> None:
    from app.numbers.service import PostgrestNumberRepository

    seen: list[tuple[str, str, dict[str, Any]]] = []
    api = PostgrestNumberRepository("http://db.test/rest/v1", "anon", client=_recording(seen), server_token=lambda: "server-token", from_request=True)
    api.finish("user-token", TENANT, "routed")
    assert [(s[0], s[1]) for s in seen] == [("number_claim_finish", "Bearer server-token")] and api.can_report()
    assert not PostgrestNumberRepository("http://db.test/rest/v1", "anon", client=_recording(seen), from_request=True).can_report()
