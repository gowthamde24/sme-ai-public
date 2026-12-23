"""The VoiceLink side of a paid extra line (23 Dec 2026): read the client, compare, write channel_count, read back. A fake VoiceLink in memory; nothing reaches the network."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest

from app.extra_lines.channel import ChannelRefused, ChannelUnknown, VoicelinkChannels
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


class Lock:
    """The database's lock per shop in miniature: one holder at a time."""

    def __init__(self, held_by_other: bool = False) -> None:
        self.holder: uuid.UUID | None = uuid.uuid4() if held_by_other else None
        self.taken = 0

    def lease(self, token: str, tenant: uuid.UUID, holder: uuid.UUID) -> bool:
        if self.holder not in (None, holder):
            return False
        self.holder, self.taken = holder, self.taken + 1
        return True

    def unlease(self, token: str, tenant: uuid.UUID, holder: uuid.UUID) -> None:
        if self.holder == holder:
            self.holder = None


def adapter(fake: FakeVoicelink, *, target: int = 2, live: int = 0, numbers: tuple[str, ...] = (SHOP,), monkeypatch: pytest.MonkeyPatch, lock: Lock | None = None,
            drift: list[str] | None = None) -> VoicelinkChannels:
    api = VoicelinkApi("u", "p", base_url="https://vl.example.test/api/v1", client=httpx.Client(base_url="https://vl.example.test/api/v1", transport=httpx.MockTransport(fake)))
    monkeypatch.setattr(api, "wallet", lambda: type("W", (), {"balance": fake.balance})())
    lock = lock or Lock()
    return VoicelinkChannels(api, enabled=True, target_for=lambda token, tenant: {"target": target, "client_id": 5911, "live": live, "numbers": list(numbers)},
                             lease=lock.lease, unlease=lock.unlease, wallet_floor_inr=500, drift=drift.append if drift is not None else None)


def test_buy_raises_the_client_to_the_target_and_reads_it_back(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1)
    lock = Lock()
    order = adapter(fake, target=2, monkeypatch=monkeypatch, lock=lock).buy(tenant_id=T, line_id=LINE, token="x")
    assert order.ref == "vl-add-ch2" and fake.client["channels"]["allocated"] == 2
    assert lock.taken == 1 and lock.holder is None, "the shop's lock was taken and freed"
    (sent,) = fake.updates
    assert sent == {"first_name": "Asha", "last_name": "Rao", "username": "s19-abc", "email": "owner@example.test", "is_active": 1, "channel_count": 2, "negative_threshold": 0.0}
    for never in ("wallet_balance", "password", "phone", "wallet_bypass", "plan_type", "inbound_rate", "outbound_rate", "pulse_seconds"):
        assert never not in sent, never


def test_a_retry_or_a_change_by_hand_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=3)   # raised by hand in the portal
    assert adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x").ref == "vl-had-ch3"
    assert fake.updates == []


def test_no_free_channel_makes_the_line_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1, free=0)
    with pytest.raises(ChannelRefused) as err:
        adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "no_free_channel" and fake.updates == []


def test_a_write_that_does_not_show_is_unknown_never_refunded_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1, ignore_update=True)
    with pytest.raises(ChannelUnknown) as err:
        adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "not_confirmed" and err.value.ref == "vl-try-ch2"


def test_a_timeout_after_the_write_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1)
    real = fake.__call__

    def timeout_after_write(request: httpx.Request) -> httpx.Response:
        answer = real(request)
        if "/reseller/client/update/" in request.url.path:
            raise httpx.ReadTimeout("slow", request=request)   # VoiceLink applied it, we never heard
        return answer

    api = VoicelinkApi("u", "p", base_url="https://vl.example.test/api/v1", client=httpx.Client(base_url="https://vl.example.test/api/v1", transport=httpx.MockTransport(timeout_after_write)))
    monkeypatch.setattr(api, "wallet", lambda: type("W", (), {"balance": 5000.0})())
    lock = Lock()
    ch = VoicelinkChannels(api, enabled=True, target_for=lambda t, x: {"target": 2, "client_id": 5911, "live": 0, "numbers": [SHOP]}, lease=lock.lease, unlease=lock.unlease, wallet_floor_inr=500)
    with pytest.raises(ChannelUnknown) as err:
        ch.buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.ref == "vl-try-ch2" and fake.client["channels"]["allocated"] == 2 and lock.holder is None


def test_a_clear_422_is_refused_and_nothing_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1, refuse_update=True)
    with pytest.raises(ChannelRefused) as err:
        adapter(fake, target=2, monkeypatch=monkeypatch).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "no_free_channel" and fake.client["channels"]["allocated"] == 1


def test_two_purchases_at_once_never_overwrite_each_other(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1)
    with pytest.raises(ChannelUnknown) as err:
        adapter(fake, target=3, monkeypatch=monkeypatch, lock=Lock(held_by_other=True)).buy(tenant_id=T, line_id=LINE, token="x")
    assert err.value.reason == "locked" and err.value.ref is None and fake.updates == [], "the second step writes nothing; the worker settles its line"


def test_other_fields_that_change_with_the_count_are_told_to_the_team(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1)
    real = fake.__call__

    def renames(request: httpx.Request) -> httpx.Response:
        answer = real(request)
        if "/reseller/client/update/" in request.url.path:
            fake.client["email"] = "changed@example.test"
        return answer

    api = VoicelinkApi("u", "p", base_url="https://vl.example.test/api/v1", client=httpx.Client(base_url="https://vl.example.test/api/v1", transport=httpx.MockTransport(renames)))
    monkeypatch.setattr(api, "wallet", lambda: type("W", (), {"balance": 5000.0})())
    told: list[str] = []
    ch = VoicelinkChannels(api, enabled=True, target_for=lambda t, x: {"target": 2, "client_id": 5911, "live": 0, "numbers": [SHOP]}, lease=lambda t, x, h: True,
                           unlease=lambda t, x, h: None, wallet_floor_inr=500, drift=told.append)
    assert ch.buy(tenant_id=T, line_id=LINE, token="x").ref == "vl-add-ch2"
    assert len(told) == 1 and "email" in told[0] and "changed@" not in told[0], "the field's name, never its value"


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
        adapter(fake, target=1, live=2, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref="vl-add-ch2", token="x")
    assert err.value.reason == "busy_now" and fake.updates == [], "two calls going on: nothing is lowered now"
    adapter(fake, target=1, live=0, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref="vl-add-ch2", token="x")
    assert fake.client["channels"]["allocated"] == 1 and fake.updates[-1]["channel_count"] == 1
    adapter(fake, target=1, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref="vl-add-ch2", token="x")
    assert len(fake.updates) == 1, "already given back: nothing written again"


def test_release_takes_back_only_what_we_added(monkeypatch: pytest.MonkeyPatch) -> None:
    by_hand = FakeVoicelink(channels=5)   # raised by hand to 5; our line added one of them
    adapter(by_hand, target=1, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref="vl-add-ch2", token="x")
    assert by_hand.client["channels"]["allocated"] == 4, "one down (ours), the hand-raised ones stay"
    had = FakeVoicelink(channels=3)
    adapter(had, target=1, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref="vl-had-ch3", token="x")
    assert had.updates == [], "the client already held it when the line was bought: nothing is taken"
    never = FakeVoicelink(channels=1)
    adapter(never, target=1, monkeypatch=monkeypatch).release(tenant_id=T, line_id=LINE, ref="vl-try-ch2", token="x")
    assert never.updates == [], "a raise whose answer was unknown and never showed: nothing to take back"


def test_the_daily_comparison_reads_only(monkeypatch: pytest.MonkeyPatch) -> None:
    short = FakeVoicelink(channels=1)
    assert adapter(short, target=2, monkeypatch=monkeypatch).compare(tenant_id=T, token="x") == "short"
    assert adapter(FakeVoicelink(channels=2), target=2, monkeypatch=monkeypatch).compare(tenant_id=T, token="x") is None
    assert short.updates == []


class Repo:
    def __init__(self) -> None:
        self.results: list[tuple[uuid.UUID, bool]] = []
        self.checks: list[tuple[uuid.UUID, str | None]] = []

    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        return {"id": str(LINE), "channel_state": "pending"}

    def channel_result(self, token: str, line_id: uuid.UUID, ok: bool, ref: str | None) -> dict[str, Any]:
        self.results.append((line_id, ok))
        return {"id": str(line_id), "channel_state": "bought" if ok else "failed", "channel_ref": ref}

    def checking(self, token: str, line_id: uuid.UUID, ref: str | None) -> dict[str, Any]:
        self.checks.append((line_id, ref))
        return {"id": str(line_id), "channel_state": "checking"}


class Answering:
    live = True

    def __init__(self, error: Exception | None = None, ref: str = "vl-add-ch2") -> None:
        self.error, self.ref = error, ref

    def buy(self, **_: Any) -> Any:
        if self.error is not None:
            raise self.error
        from app.extra_lines.channel import ChannelOrder

        return ChannelOrder(ref=self.ref)


def test_no_line_ever_waits_refused_is_refunded_at_once_and_unknown_is_checking() -> None:
    from app.extra_lines.service import LinesBlocked

    repo = Repo()
    with pytest.raises(LinesBlocked):
        ExtraLinesService(repo, Answering(ChannelRefused("no_free_channel"))).add("x", T, "key_1")  # type: ignore[arg-type]
    assert repo.results == [(LINE, False)], "no free channel: the money goes back at once"
    row = ExtraLinesService(repo, Answering(ChannelUnknown("vendor_unknown", "vl-try-ch2"))).add("x", T, "key_2")  # type: ignore[arg-type]
    assert row["channel_state"] == "checking" and repo.checks == [(LINE, "vl-try-ch2")] and len(repo.results) == 1


def test_a_checking_line_found_raised_is_ours_to_give_back_later() -> None:
    from app.extra_lines.channel import ChannelOrder
    from app.extra_lines.service import _settled_ref

    assert _settled_ref(ChannelOrder(ref="vl-had-ch2"), "vl-try-ch2") == "vl-add-ch2"
    assert _settled_ref(ChannelOrder(ref="vl-had-ch3"), None) == "vl-had-ch3"
    assert _settled_ref(ChannelOrder(ref="vl-had-ch1"), "vl-try-ch2") == "vl-had-ch1"
