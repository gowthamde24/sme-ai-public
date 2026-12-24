"""The extra channel's one writer on the real stack (23 Dec 2026, migration 20261231998780): the API's check and charge through the billing account, the worker's pass with its
OWN scheduler account and the real database rules (extra_channel_observe, expire, refuse_newest), against a fake VoiceLink in memory. Nothing reaches VoiceLink.

What is proved: a purchase starts 'checking'; a lost answer after the write comes right in the next pass and the line works (no second write, no hold); a line VoiceLink never
shows is refunded after 15 minutes and the client is brought back down; an ended line's channel is given back; two presses of the same button at once make one line and one
charge; another shop's same key is its own line."""

# ruff: noqa: E501, S608

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import operator_sql
import pytest
from conftest import Stack, User, password_token

from app.extra_lines.channel import VoicelinkChannels
from app.extra_lines.service import (
    ExtraLinesService,
    LineRoom,
    LinesBlocked,
    PostgrestLinesRepository,
)
from app.telephony.voicelink_api import VoicelinkApi

BASE_URL = "https://vl.example.test/api/v1"


class FakeVoicelink:
    """VoiceLink's client list, profile and Update Client in memory (the same shapes as the unit tests' fake)."""

    def __init__(self) -> None:
        self.clients: dict[int, dict[str, Any]] = {}
        self.free = 5
        self.updates: list[tuple[int, int]] = []
        self.lose_next_answer = False
        self.lock = threading.Lock()

    def add(self, client_id: int, number: str) -> None:
        self.clients[client_id] = {"id": client_id, "first_name": "Test", "last_name": "Shop", "username": f"s19-{client_id}", "email": f"shop{client_id}@example.test",
                                   "phone": "+910000000000", "is_active": 1, "name": "Test Shop", "is_verified": True, "currency": "INR",
                                   "wallet": {"balance": 0, "currency": "INR", "negative_threshold": 0}, "channels": {"allocated": 1},
                                   "dids": [{"did_number": number, "did_id": client_id}]}

    def count(self, client_id: int) -> int:
        return int(self.clients[client_id]["channels"]["allocated"])

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        with self.lock:
            if path.endswith("/login"):
                return httpx.Response(200, json={"status": True, "data": {"access_token": "t"}})
            if path.endswith("/reseller/clients"):
                return httpx.Response(200, json={"status": True, "data": list(self.clients.values())})
            if path.endswith("/reseller/profile"):
                return httpx.Response(200, json={"status": True, "data": {"channels": {"available": self.free}, "wallet": {"balance": 5000}}})
            if "/reseller/client/update/" in path:
                client_id, body = int(path.rsplit("/", 1)[1]), json.loads(request.content)
                old = self.count(client_id)
                self.clients[client_id]["channels"]["allocated"] = body["channel_count"]
                self.free -= body["channel_count"] - old
                self.updates.append((client_id, body["channel_count"]))
                if self.lose_next_answer:
                    self.lose_next_answer = False
                    raise httpx.ReadTimeout("slow", request=request)   # applied at VoiceLink, never heard
                return httpx.Response(200, json={"status": True, "data": {"client_id": client_id}})
        return httpx.Response(404, json={"status": False})


class Shop:
    def __init__(self, stack: Stack, tenant: str, owner: User, client_id: int, number: str) -> None:
        self.stack, self.tenant, self.owner, self.client_id, self.number = stack, tenant, owner, client_id, number


def line_state(line_id: str) -> str:
    return operator_sql.sql(f"select channel_state || '/' || status from pricing.extra_lines where id = '{line_id}'")


def balance(tenant: str) -> int:
    return int(operator_sql.sql(f"select pricing.balance_of('{tenant}')"))


@pytest.fixture(scope="module")
def world(eval_world: Any, stack: Stack, signup: Any) -> Iterator[dict[str, Any]]:
    billing = signup("xchan-billing", mfa=False)
    sched = signup("xchan-worker", mfa=False)
    saved = operator_sql.sql("select enabled::text || ',' || price_paise from ops.line_settings")
    shops: dict[str, Shop] = {}
    try:
        operator_sql.sql(f"select app.operator_register_billing_webhook('{billing.email}')")
        operator_sql.sql(f"select app.operator_register_scheduler('{sched.email}')")
        operator_sql.sql("update ops.line_settings set enabled = true where only_row")
        base_id = 900000 + uuid.uuid4().int % 90000
        for label, tenant in (("a", eval_world.a), ("b", eval_world.b)):
            client_id, number = base_id + (0 if label == "a" else 1), f"+9180{base_id + (0 if label == 'a' else 1):08d}"
            operator_sql.sql(f"insert into public.phone_numbers (tenant_id, number, provider, inbound_on, label) values ('{tenant.id}', '{number}', 'voicelink', true, 'xchan')")
            operator_sql.sql(f"insert into telephony.business_clients (tenant_id, client_id, account_type, state, created_by) values ('{tenant.id}', {client_id}, 'business', 'verified', '{tenant.users['owner'].id}') on conflict (tenant_id) do update set client_id = excluded.client_id, state = 'verified', channel_base = null, channel_seen = null, channel_prev = null, channel_tried = null, channel_odd = null, channel_short_since = null, channel_over_since = null, channel_hold = null")
            operator_sql.sql(f"select pricing.credit('{tenant.id}', 'topup', 'xchan-{uuid.uuid4().hex[:12]}', 200000)")
            shops[label] = Shop(stack, str(tenant.id), tenant.users["owner"], client_id, number)
        fake = FakeVoicelink()
        for shop in shops.values():
            fake.add(shop.client_id, shop.number.lstrip("+"))
        repo = PostgrestLinesRepository(stack.rest, stack.anon_key, server_token=lambda: password_token(stack, billing.email, billing.password), from_request=True)
        api = VoicelinkApi("u", "p", base_url=BASE_URL, client=httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(fake)))
        api.wallet = lambda: type("W", (), {"balance": 5000.0})()  # type: ignore[method-assign]
        channels = VoicelinkChannels(api, repo, enabled=True, wallet_floor_inr=500)
        service = ExtraLinesService(repo, channels, room=LineRoom(most=50, warn_at=50))   # the API writes the number itself, through its server account
        yield {"fake": fake, "service": service, "repo": repo, "channels": channels, "shops": shops, "worker": lambda: password_token(stack, sched.email, sched.password)}
    finally:
        enabled, price = saved.split(",")
        operator_sql.sql(f"update ops.line_settings set sold_max = null, enabled = {enabled}, price_paise = {price} where only_row")
        for shop in shops.values():
            operator_sql.sql(f"delete from pricing.extra_lines where tenant_id = '{shop.tenant}'")
            operator_sql.sql(f"delete from telephony.business_clients where tenant_id = '{shop.tenant}' and client_id = {shop.client_id}")
            operator_sql.sql(f"delete from public.phone_numbers where tenant_id = '{shop.tenant}' and label = 'xchan'")
        operator_sql.sql("delete from admin.alerts where kind = 'extra_channel'")
        operator_sql.sql(f"select app.operator_remove_billing_webhook('{billing.email}')")
        operator_sql.sql(f"select app.operator_remove_scheduler('{sched.email}')")


def test_buy_lost_answer_next_pass_working_then_expire_and_lower(world: dict[str, Any]) -> None:
    fake, service, channels, shop = world["fake"], world["service"], world["channels"], world["shops"]["a"]
    before = balance(shop.tenant)
    line = service.add(shop.owner.token, uuid.UUID(shop.tenant), f"xa-{uuid.uuid4().hex[:10]}")
    assert line_state(line["id"]) == "checking/active" and balance(shop.tenant) == before - 19900

    fake.lose_next_answer = True
    channels.run(world["worker"]())
    assert fake.count(shop.client_id) == 2 and line_state(line["id"]) == "checking/active", "the raise landed, we never heard"
    channels.run(world["worker"]())
    assert line_state(line["id"]) == "bought/active" and fake.updates.count((shop.client_id, 2)) == 1, "the next read confirmed it: no second write"
    assert operator_sql.sql(f"select coalesce(channel_hold, 'none') from telephony.business_clients where tenant_id = '{shop.tenant}'") == "none"

    # a purchase with no free channel is refused before any charge; a line VoiceLink never shows is refunded after 15 minutes
    fake.free = 0
    unpaid = balance(shop.tenant)
    with pytest.raises(LinesBlocked):   # no free channel: the check before a charge refuses
        service.add(shop.owner.token, uuid.UUID(shop.tenant), f"xa-{uuid.uuid4().hex[:10]}")
    assert balance(shop.tenant) == unpaid, "nothing charged"
    fake.free = 5
    third = service.add(shop.owner.token, uuid.UUID(shop.tenant), f"xa-{uuid.uuid4().hex[:10]}")
    operator_sql.sql(f"update pricing.extra_lines set checking_since = now() - interval '16 minutes' where id = '{third['id']}'")
    paid = balance(shop.tenant)
    channels.run(world["worker"]())
    assert line_state(third["id"]) == "failed/ended" and balance(shop.tenant) == paid + 19900, "refunded at the start of the pass, once"
    assert fake.count(shop.client_id) == 2

    # the first line ends: its channel is given back
    operator_sql.sql(f"update pricing.extra_lines set status = 'ended', ended_at = now() where id = '{line['id']}'")
    channels.run(world["worker"]())
    assert fake.count(shop.client_id) == 1 and line_state(line["id"]) == "released/ended"


def test_raised_never_confirmed_refunded_then_lowered(world: dict[str, Any]) -> None:
    """VoiceLink took the raise but the worker never confirmed it in time: the line is refunded after 15 minutes and the next pass brings the client back down."""
    fake, service, channels, shop = world["fake"], world["service"], world["channels"], world["shops"]["b"]
    line = service.add(shop.owner.token, uuid.UUID(shop.tenant), f"xr-{uuid.uuid4().hex[:10]}")
    start = fake.count(shop.client_id)
    fake.lose_next_answer = True
    channels.run(world["worker"]())
    assert fake.count(shop.client_id) == start + 1 and line_state(line["id"]) == "checking/active"
    operator_sql.sql(f"update pricing.extra_lines set checking_since = now() - interval '16 minutes' where id = '{line['id']}'")
    paid = balance(shop.tenant)
    channels.run(world["worker"]())
    assert line_state(line["id"]) == "failed/ended" and balance(shop.tenant) == paid + 19900, "refunded once, at the start of the pass"
    assert fake.count(shop.client_id) == start, "and the same pass put the client back down"
    assert operator_sql.sql(f"select coalesce(channel_hold, 'none') from telephony.business_clients where tenant_id = '{shop.tenant}'") == "none", "the raise we tried is no hand change"


def test_two_presses_at_once_make_one_line_and_another_shops_same_key_is_its_own(world: dict[str, Any]) -> None:
    service, a, b = world["service"], world["shops"]["a"], world["shops"]["b"]
    key = f"xk-{uuid.uuid4().hex[:10]}"
    before = balance(a.tenant)
    got: list[Any] = []

    def press() -> None:
        try:
            got.append(service.add(a.owner.token, uuid.UUID(a.tenant), key)["id"])
        except Exception as exc:  # noqa: BLE001 - recorded for the assertion
            got.append(exc)

    threads = [threading.Thread(target=press) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len({g for g in got if isinstance(g, str)}) == 1 and all(isinstance(g, str) for g in got), got
    assert balance(a.tenant) == before - 19900, "one charge"
    other = service.add(b.owner.token, uuid.UUID(b.tenant), key)["id"]
    assert other not in got and operator_sql.sql(f"select tenant_id::text from pricing.extra_lines where id = '{other}'") == b.tenant


def test_two_shops_buying_the_last_place_at_once_only_one_gets_it(world: dict[str, Any]) -> None:
    """Migration 998811, two real connections: shop A's purchase holds the one lock for all shops in an open transaction; shop B's waits for it, then counts A's line and is refused, uncharged."""
    a, b = world["shops"]["a"], world["shops"]["b"]
    most = int(operator_sql.sql("select app.extra_lines_sold() + 1"))
    operator_sql.sql(f"update ops.line_settings set sold_max = {most} where only_row")
    mails: list[str] = []
    service = ExtraLinesService(world["repo"], world["channels"], room=LineRoom(most=most, warn_at=1000), mail=lambda subject, detail: mails.append(subject))
    before_a, before_b = balance(a.tenant), balance(b.tenant)
    first: list[tuple[int, str, str]] = []
    held = threading.Thread(target=lambda: first.append(operator_sql.sql_result(operator_sql.as_user(str(a.owner.id), f"select public.extra_line_buy('{a.tenant}', 'xq-{uuid.uuid4().hex[:10]}');", hold_seconds=4.0))))
    held.start()
    try:
        deadline = time.monotonic() + 20
        lock = "select count(*) from pg_locks where locktype = 'advisory' and granted and ((classid::bigint << 32) | objid::bigint) = hashtextextended('extra_lines:room', 0)"
        while operator_sql.sql(lock) != "1":
            assert time.monotonic() < deadline and held.is_alive(), f"the first purchase never held the lock: {first}"
            time.sleep(0.1)
        with pytest.raises(LinesBlocked) as full:
            service.add(b.owner.token, uuid.UUID(b.tenant), f"xq-{uuid.uuid4().hex[:10]}")
    finally:
        held.join()
    assert full.value.reason == "server_full" and first[0][0] == 0, first
    assert balance(a.tenant) == before_a - 19900 and balance(b.tenant) == before_b, "one line, one charge"
    assert mails == ["An extra line could not be sold: no room"] and operator_sql.sql("select count(*) from admin.alerts where key like 'xlines:full:%'") == "1"
