"""The VoiceLink side of a paid extra line (23 Dec 2026): read the client, compare, write channel_count, read back. A fake VoiceLink in memory; nothing reaches the network."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest

from app.extra_lines.channel import ChannelRefused, VoicelinkChannels
from app.extra_lines.service import ExtraLinesService
from app.telephony.voicelink_api import VoicelinkApi

T = uuid.UUID("11111111-1111-4111-8111-111111111111")
LINE = uuid.UUID("22222222-2222-4222-8222-222222222222")
SHOP = "918044440101"


class FakeVoicelink:
    def __init__(self, *, channels: int = 1, numbers: tuple[str, ...] = (SHOP,), free: int = 2, balance: float = 5000.0, refuse_update: bool = False, ignore_update: bool = False) -> None:
        self.client: dict[str, Any] = {"id": 5911, "first_name": "Asha", "last_name": "Rao", "username": "s19-abc", "email": "owner@example.test", "phone": "+910000000000", "is_active": 1,
                       "name": "Asha Rao", "is_verified": True, "member_since": "2026-12-01", "currency": "INR",
                       "wallet": {"balance": 0, "currency": "INR", "negative_threshold": 0}, "channels": {"allocated": channels},
                       "dids": [{"did_number": n, "did_id": i} for i, n in enumerate(numbers)]}
        self.free, self.balance, self.refuse_update, self.ignore_update = free, balance, refuse_update, ignore_update
        self.updates: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/login"):
            return httpx.Response(200, json={"status": True, "data": {"access_token": "t"}})
        if path.endswith("/reseller/clients"):
            return httpx.Response(200, json={"status": True, "data": [self.client]})
        if path.endswith("/reseller/profile"):
            return httpx.Response(200, json={"status": True, "data": {"channels": {"available": self.free}, "wallet": {"balance": self.balance}}})
        if "/reseller/client/update/" in path:
            body = json.loads(request.content)
            self.updates.append(body)
            if self.refuse_update:
                return httpx.Response(422, json={"status": False, "message": "Channel count cannot exceed available channels (0)."})
            if not self.ignore_update:
                old = self.client["channels"]["allocated"]
                self.client["channels"]["allocated"] = body["channel_count"]
                self.free -= body["channel_count"] - old
            return httpx.Response(200, json={"status": True, "data": {"client_id": 5911}, "message": "Client updated successfully."})
        return httpx.Response(404, json={"status": False, "message": "not here"})


def adapter(fake: FakeVoicelink, *, target: int = 2, live: int = 0, numbers: tuple[str, ...] = (SHOP,), monkeypatch: pytest.MonkeyPatch) -> VoicelinkChannels:
    api = VoicelinkApi("u", "p", base_url="https://vl.example.test/api/v1", client=httpx.Client(base_url="https://vl.example.test/api/v1", transport=httpx.MockTransport(fake)))
    monkeypatch.setattr(api, "wallet", lambda: type("W", (), {"balance": fake.balance})())
    return VoicelinkChannels(api, enabled=True, client_for=lambda token, tenant: 5911, target_for=lambda token, tenant: {"target": target, "live": live, "numbers": list(numbers)}, wallet_floor_inr=500)


def test_buy_raises_the_client_to_the_target_and_reads_it_back(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1)
    order = adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert order.ref == "vl-ch2" and fake.client["channels"]["allocated"] == 2
    (sent,) = fake.updates
    assert sent == {"first_name": "Asha", "last_name": "Rao", "username": "s19-abc", "email": "owner@example.test", "is_active": 1, "channel_count": 2, "negative_threshold": 0.0}
    for never in ("wallet_balance", "password", "phone", "wallet_bypass", "plan_type", "inbound_rate", "outbound_rate", "pulse_seconds"):
        assert never not in sent, never


def test_a_retry_or_a_change_by_hand_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=3)   # raised by hand in the portal
    assert adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x").ref == "vl-ch3"
    assert fake.updates == []


def test_no_free_channel_makes_the_line_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1, free=0)
    with pytest.raises(ChannelRefused) as err:
        adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "no_free_channel" and fake.updates == []


def test_a_write_that_does_not_show_is_not_confirmed(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1, ignore_update=True)
    with pytest.raises(ChannelRefused) as err:
        adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "not_confirmed"


def test_never_writes_to_a_client_that_holds_other_numbers_or_not_ours(monkeypatch: pytest.MonkeyPatch) -> None:
    shared = FakeVoicelink(channels=2, numbers=(SHOP, "918044449999"))   # like 5879: the shop's number and another shop's
    with pytest.raises(ChannelRefused) as err:
        adapter(shared, target=3, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "client_mismatch" and shared.updates == []
    empty = FakeVoicelink(channels=1, numbers=())   # like 5911: our table's client holds no number
    with pytest.raises(ChannelRefused) as err:
        adapter(empty, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "client_mismatch" and empty.updates == []


def test_release_never_goes_below_the_target_or_the_calls_going_on(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=2)
    with pytest.raises(ChannelRefused) as err:
        adapter(fake, target=1, live=2, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref=None, token="x")
    assert err.value.reason == "busy_now" and fake.updates == [], "two calls going on: nothing is lowered now"
    adapter(fake, target=1, live=0, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref=None, token="x")
    assert fake.client["channels"]["allocated"] == 1 and fake.updates[-1]["channel_count"] == 1
    adapter(fake, target=1, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref=None, token="x")
    assert len(fake.updates) == 1, "already given back: nothing written again"


def test_the_switch_and_the_account_come_first(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink()
    api = VoicelinkApi("u", "p", base_url="https://vl.example.test/api/v1", client=httpx.Client(base_url="https://vl.example.test/api/v1", transport=httpx.MockTransport(fake)))
    with pytest.raises(ChannelRefused) as err:
        VoicelinkChannels(api, enabled=False, client_for=lambda t, x: 5911, target_for=lambda t, x: {}).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "switch_off"
    with pytest.raises(ChannelRefused) as err:
        VoicelinkChannels(api, enabled=True, client_for=lambda t, x: None, target_for=lambda t, x: {}).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "no_account"


class Repo:
    def __init__(self) -> None:
        self.results: list[tuple[uuid.UUID, bool]] = []

    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        return {"id": str(LINE), "channel_state": "pending"}

    def channel_result(self, token: str, line_id: uuid.UUID, ok: bool, ref: str | None) -> dict[str, Any]:
        self.results.append((line_id, ok))
        return {"id": str(line_id), "channel_state": "bought" if ok else "failed"}


class Refusing:
    live = True

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def buy(self, **_: Any) -> Any:
        raise ChannelRefused(self.reason)

    def release(self, **_: Any) -> None:
        raise ChannelRefused(self.reason)


def test_a_waiting_line_keeps_its_money_and_a_failed_one_gets_it_back() -> None:
    repo = Repo()
    row = ExtraLinesService(repo, Refusing("no_free_channel")).add("x", T, "key_1")  # type: ignore[arg-type]
    assert row["channel_state"] == "pending" and repo.results == [], "waiting for a free channel: paid, not counted, not refunded"
    from app.extra_lines.service import LinesBlocked

    with pytest.raises(LinesBlocked):
        ExtraLinesService(repo, Refusing("client_mismatch")).add("x", T, "key_2")  # type: ignore[arg-type]
    assert repo.results == [(LINE, False)], "a line that cannot get a channel: the money goes back (channel_result false)"
