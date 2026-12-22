# ruff: noqa: E501
"""Routing a bought number to our bot (18 Dec 2026) against a FAKE VoiceLink: one bot per business client, one routing per number, every step read first so a retry or a race makes nothing twice. No real service is called."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.numbers.buyer import BuyerSettings, PickerRefused, buy, finish_setup
from app.numbers.routing import (
    BotAddress,
    RoutingRefused,
    bot_name,
    ensure_bot,
    ensure_routed,
    ensure_routing,
)
from app.telephony.voicelink_api import VoicelinkApi

NUMBER = "+919876543210"
ADDRESS = BotAddress("wss://api.test/v1/telephony/voicelink/ws/SECRET1", "https://api.test/v1/telephony/voicelink/webhook/SECRET1")


class Fake:
    """VoiceLink's side: bots (with an owner), one routing record per number, a purchase, and a log of every call."""

    def __init__(self, *, bots: list[dict[str, Any]] | None = None, routings: list[dict[str, Any]] | None = None, bot_create_fails: bool = False, routing_fails: bool = False, did_client: int = 5879) -> None:
        self.bots = bots or []
        self.routings = routings or []
        self.bot_create_fails, self.routing_fails, self.did_client = bot_create_fails, routing_fails, did_client
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.next_bot = 700

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        path = request.url.path.split("/api/v1")[-1]
        self.calls.append((request.method, path, body))
        def ok(data: Any) -> httpx.Response:
            return httpx.Response(200, json={"data": data, "status": True})

        if path == "/auth/login":
            return ok({"access_token": "t"})
        if path == "/reseller/profile":
            return ok({"wallet": {"balance": 4000, "currency": "INR"}})
        if path == "/reseller/purchase/dids":
            return ok({"data": [{"id": 31, "did_type": 2, "did_number": NUMBER, "type_label": "Mobile", "monthly_rate": 299, "total_price": 299}]})
        if path == "/reseller/purchase/lock-did":
            return ok({"order_id": 5, "locked_dids": [{"did_id": 31, "total_price": 299}], "order_number": "ORD-1"})
        if path.startswith("/reseller/purchase/summary/"):
            return ok({"total": 299, "did_count": 1, "channel_count": 0, "wallet_balance": 4000})
        if path == "/reseller/purchase/confirm":
            return ok({"order_number": "ORD-1", "total": 299})
        if path == "/reseller/client/map-did":
            self.did_client = body["client_id"]
            return ok({"did_id": 31})
        if path == "/reseller/did/purchased":
            return ok({"data": [{"id": 31, "did_number": NUMBER.lstrip("+"), "client_id": self.did_client, "status": 2}]})
        if path == "/websocket-bot/list":
            wanted = request.url.params.get("client_id")
            return ok({"data": [b for b in self.bots if wanted is None or str(b["client_id"]) == wanted]})
        if path == "/websocket-bot/create":
            if self.bot_create_fails:
                return httpx.Response(422, json={"status": False})
            self.next_bot += 1
            self.bots.append({"id": self.next_bot, "bot_name": body["bot_name"], "client_id": body["client_id"], "status": 1, "websocket_url": body["websocket_url"], "webhook_url": body["webhook_url"]})
            return ok({"id": self.next_bot})
        if path.startswith("/websocket-bot/update/"):
            bot = next(b for b in self.bots if b["id"] == int(path.rsplit("/", 1)[1]))
            bot.update(websocket_url=body["websocket_url"], webhook_url=body["webhook_url"], status=body["status"])
            return ok({"id": bot["id"]})
        if path == "/call-routing/list":
            return ok(self.routings)
        if path == "/call-routing/create":
            if self.routing_fails:
                return httpx.Response(422, json={"status": False})
            self.routings.append({"id": 90 + len(self.routings), "did_id": body["did_id"], "status": 1, "for_inbound_call": 3, "for_outbound_call": 3, "inbound_websocket_bot_id": body["inbound_websocket_bot_id"], "outbound_websocket_bot_id": body["outbound_websocket_bot_id"]})
            return ok({"id": 90})
        if path.startswith("/call-routing/update/"):
            row = next(r for r in self.routings if r["id"] == int(path.rsplit("/", 1)[1]))
            row.update(status=1, inbound_websocket_bot_id=body["inbound_websocket_bot_id"], outbound_websocket_bot_id=body["outbound_websocket_bot_id"], for_inbound_call=3, for_outbound_call=3)
            return ok({"id": row["id"]})
        return httpx.Response(404)

    def api(self) -> VoicelinkApi:
        return VoicelinkApi("u", "p", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(self.handler)))

    def writes(self, suffix: str) -> int:
        return sum(1 for m, p, _ in self.calls if m == "POST" and p.startswith(suffix))


def settings(client: int = 6488, with_address: bool = True) -> BuyerSettings:
    return BuyerSettings(client_id=client, bot_id=1362, shared_client_id=5879, address_for=(lambda: ADDRESS) if with_address else None)


def test_a_business_client_without_a_bot_gets_one_then_the_routing() -> None:
    fake = Fake()
    bought = buy(fake.api(), settings(), NUMBER, "mobile")
    assert bought.complete
    assert fake.writes("/websocket-bot/create") == 1 and fake.writes("/call-routing/create") == 1
    created = next(b for _, p, b in fake.calls if p == "/websocket-bot/create")
    assert created["bot_name"] == bot_name(6488) == "Stack19 6488" and created["client_id"] == 6488 and created["status"] == 1
    routed = next(b for _, p, b in fake.calls if p == "/call-routing/create")
    assert routed["inbound_websocket_bot_id"] == routed["outbound_websocket_bot_id"] == fake.bots[0]["id"], "the bot of THIS client, not the shared one"


def test_our_own_client_keeps_the_shared_bot_and_no_bot_is_made() -> None:
    fake = Fake()
    assert buy(fake.api(), settings(client=5879), NUMBER, "mobile").complete
    assert fake.writes("/websocket-bot/create") == 0
    assert next(b for _, p, b in fake.calls if p == "/call-routing/create")["inbound_websocket_bot_id"] == 1362


def test_an_existing_bot_of_the_client_is_used_not_made_again() -> None:
    fake = Fake(bots=[{"id": 55, "bot_name": "Stack19 6488", "client_id": 6488, "status": 1, "websocket_url": ADDRESS.websocket_url, "webhook_url": ADDRESS.webhook_url}])
    assert buy(fake.api(), settings(), NUMBER, "mobile").complete
    assert fake.writes("/websocket-bot/create") == 0 and fake.writes("/websocket-bot/update") == 0
    assert next(b for _, p, b in fake.calls if p == "/call-routing/create")["inbound_websocket_bot_id"] == 55


def test_a_second_run_makes_nothing_twice() -> None:
    fake = Fake()
    api = fake.api()
    ensure_routed(api, client_id=6488, did_id=31, shared_client_id=5879, shared_bot_id=1362, address_for=lambda: ADDRESS)
    ensure_routed(api, client_id=6488, did_id=31, shared_client_id=5879, shared_bot_id=1362, address_for=lambda: ADDRESS)
    assert len(fake.bots) == 1 and len(fake.routings) == 1
    assert fake.writes("/websocket-bot/create") == 1 and fake.writes("/call-routing/create") == 1 and fake.writes("/call-routing/update") == 0


def test_a_rotated_token_updates_the_bot_address_and_an_inactive_bot_is_repaired() -> None:
    old = BotAddress("wss://api.test/v1/telephony/voicelink/ws/OLD", "https://api.test/v1/telephony/voicelink/webhook/OLD")
    fake = Fake(bots=[{"id": 55, "bot_name": "Stack19 6488", "client_id": 6488, "status": 0, "websocket_url": old.websocket_url, "webhook_url": old.webhook_url}])
    assert ensure_bot(fake.api(), 6488, ADDRESS) == 55
    assert fake.writes("/websocket-bot/update") == 1 and fake.writes("/websocket-bot/create") == 0
    assert fake.bots[0]["websocket_url"] == ADDRESS.websocket_url and fake.bots[0]["status"] == 1


def test_a_routing_that_points_elsewhere_is_updated_not_duplicated() -> None:
    fake = Fake(routings=[{"id": 90, "did_id": 31, "status": 1, "for_inbound_call": 3, "for_outbound_call": 3, "inbound_websocket_bot_id": 1362, "outbound_websocket_bot_id": 1362}])
    ensure_routing(fake.api(), 31, 55)
    assert fake.writes("/call-routing/create") == 0 and fake.writes("/call-routing/update") == 1 and fake.routings[0]["inbound_websocket_bot_id"] == 55


def test_a_refused_bot_creation_leaves_the_number_mapped_and_says_a_closed_word() -> None:
    fake = Fake(bot_create_fails=True)
    bought = buy(fake.api(), settings(), NUMBER, "mobile")
    assert bought.stage == "mapped" and not bought.complete, "bought and mapped, not routed: the worker finishes it"
    with pytest.raises(RoutingRefused) as info:
        ensure_bot(fake.api(), 6488, ADDRESS)
    assert info.value.reason == "bot_failed"


def test_a_refused_routing_leaves_the_number_mapped() -> None:
    fake = Fake(routing_fails=True)
    assert buy(fake.api(), settings(), NUMBER, "mobile").stage == "mapped"


def test_finish_setup_completes_a_stuck_number_and_never_buys() -> None:
    fake = Fake(routing_fails=True)
    buy(fake.api(), settings(), NUMBER, "mobile")
    fake.routing_fails = False
    assert finish_setup(fake.api(), settings(), NUMBER) == "routed"
    assert finish_setup(fake.api(), settings(), NUMBER) == "routed", "a second pass changes nothing"
    assert fake.writes("/reseller/purchase/confirm") == 1, "one purchase only"
    assert len(fake.bots) == 1 and len(fake.routings) == 1


def test_finish_setup_gives_a_number_that_was_not_assigned_to_the_business_client() -> None:
    fake = Fake(did_client=5911)
    assert finish_setup(fake.api(), settings(), NUMBER) == "routed"
    assert fake.did_client == 6488


def test_finish_setup_names_a_closed_reason_when_the_number_is_unknown() -> None:
    fake = Fake()
    fake.handler = lambda request: httpx.Response(200, json={"data": {"access_token": "t"}, "status": True}) if request.url.path.endswith("/auth/login") else httpx.Response(200, json={"data": {"data": []}, "status": True})  # type: ignore[method-assign]
    with pytest.raises(PickerRefused) as info:
        finish_setup(fake.api(), settings(), NUMBER)
    assert info.value.reason == "vendor_unavailable"


def test_without_an_address_supplier_only_the_shared_bot_is_tried() -> None:
    fake = Fake()
    assert buy(fake.api(), settings(with_address=False), NUMBER, "mobile").complete
    assert fake.writes("/websocket-bot/create") == 0


def test_a_staff_retry_after_a_finished_route_writes_nothing_at_voicelink() -> None:
    """Staff console 'retry' (18 Dec 2026, PR-3) puts a purchase back to `bought`; the finisher then runs finish_setup again. On a number that is already mapped
    and routed, that run must not make a second bot, a second routing or a second assignment: only reads."""
    fake = Fake()
    buy(fake.api(), settings(), NUMBER, "mobile")
    assert finish_setup(fake.api(), settings(), NUMBER) == "routed"
    writes_before = [(m, p) for m, p, _ in fake.calls if m != "GET" and p != "/auth/login"]   # a fresh client signs in each run: that is not a change
    assert finish_setup(fake.api(), settings(), NUMBER) == "routed"   # the retry
    writes_after = [(m, p) for m, p, _ in fake.calls if m != "GET" and p != "/auth/login"]
    assert writes_after == writes_before, "the retry only read"
    assert len(fake.bots) == 1 and len(fake.routings) == 1
