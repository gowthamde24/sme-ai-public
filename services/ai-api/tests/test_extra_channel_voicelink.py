"""The VoiceLink side of an extra channel, one writer (23 Dec 2026, migration 20261231998780): the API's check before a charge, the worker's pass that reads, compares and writes
only when the count differs, and the daily comparison. A fake VoiceLink in memory and the database's rules in miniature (proven for real in pgTAP 291); nothing reaches the
network."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest

from app.extra_lines.channel import ChannelRefused, VoicelinkChannels
from app.telephony.voicelink_api import VoicelinkApi

T = uuid.UUID("11111111-1111-4111-8111-111111111111")
SHOP = "918044440101"
BASE_URL = "https://vl.example.test/api/v1"


class FakeVoicelink:
    def __init__(self, *, channels: int = 1, numbers: tuple[str, ...] = (SHOP,), free: int = 2, balance: float = 5000.0) -> None:
        self.client: dict[str, Any] = {"id": 5911, "first_name": "Asha", "last_name": "Rao", "username": "s19-abc", "email": "owner@example.test", "phone": "+910000000000", "is_active": 1,
                                       "name": "Asha Rao", "is_verified": True, "member_since": "2026-12-01", "currency": "INR",
                                       "wallet": {"balance": 0, "currency": "INR", "negative_threshold": 0}, "channels": {"allocated": channels},
                                       "dids": [{"did_number": n, "did_id": i} for i, n in enumerate(numbers)]}
        self.free, self.balance = free, balance
        self.updates: list[dict[str, Any]] = []
        self.fail_reads = 0                  # the next N reads of the client list answer 503
        self.fail_write: str | None = None   # "timeout_after" (applied, never heard), "503" (not applied), "422" (no channel)
        self.after_write: Any = None         # a test's hook: change something at VoiceLink as the write lands

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/login"):
            return httpx.Response(200, json={"status": True, "data": {"access_token": "t"}})
        if path.endswith("/reseller/clients"):
            if self.fail_reads:
                self.fail_reads -= 1
                return httpx.Response(503, json={"status": False})
            return httpx.Response(200, json={"status": True, "data": [self.client]})
        if path.endswith("/reseller/profile"):
            return httpx.Response(200, json={"status": True, "data": {"channels": {"available": self.free}, "wallet": {"balance": self.balance}}})
        if "/reseller/client/update/" in path:
            body = json.loads(request.content)
            self.updates.append(body)
            mode, self.fail_write = self.fail_write, None
            if mode == "422":
                return httpx.Response(422, json={"status": False, "message": "Channel count cannot exceed available channels (0)."})
            if mode == "503":
                return httpx.Response(503, json={"status": False})
            old = self.client["channels"]["allocated"]
            self.client["channels"]["allocated"] = body["channel_count"]
            self.free -= body["channel_count"] - old
            if self.after_write is not None:
                self.after_write(self)
            if mode == "timeout_after":
                raise httpx.ReadTimeout("slow", request=request)
            return httpx.Response(200, json={"status": True, "data": {"client_id": 5911}, "message": "Client updated successfully."})
        return httpx.Response(404, json={"status": False, "message": "not here"})


class Store:
    """The database's rules in miniature (extra_channel_observe and friends; the real ones are proven in pgTAP 291)."""

    def __init__(self, *, lines: list[str] | None = None, live: int = 0, numbers: tuple[str, ...] = (SHOP,)) -> None:
        self.base: int | None = None
        self.seen: int | None = None
        self.tried: list[int] = []
        self.odd: int | None = None
        self.held: str | None = None
        self.expire_due = False   # a test sets it: the checking lines have waited 15 minutes
        self.short_minutes: int | None = None
        self.over_minutes: int | None = None
        self.touched = 0
        self.lines = list(lines or [])   # each 'checking', 'bought' or 'failed', oldest first
        self.live, self.numbers = live, numbers
        self.slot: uuid.UUID | None = None
        self.reports: list[tuple[str, str]] = []
        self.observed: list[tuple[int, bool]] = []

    def _held_lines(self) -> int:
        return sum(1 for x in self.lines if x == "bought")

    def _lines(self) -> int:
        return sum(1 for x in self.lines if x in ("checking", "bought"))

    def state(self) -> dict[str, Any]:
        return {"tenant_id": str(T), "client_id": 5911, "base": self.base, "seen": self.seen, "tried": self.tried, "hold": self.held, "lines": self._lines(), "checking": self.lines.count("checking"),
                "wanted": None if self.base is None else self.base + self._lines(), "live": self.live, "numbers": list(self.numbers), "short_minutes": self.short_minutes, "over_minutes": self.over_minutes}

    def channel_target(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self.state()

    def expire(self, token: str) -> int:   # one line per call, like the database
        if self.expire_due:
            for i, x in enumerate(self.lines):
                if x == "checking":
                    self.lines[i] = "failed"
                    return 1
        return 0

    def slot_take(self, token: str, name: str, holder: uuid.UUID, seconds: int) -> bool:
        if self.slot not in (None, holder):
            return False
        self.slot = holder
        return True

    def slot_done(self, token: str, name: str, holder: uuid.UUID) -> None:
        if self.slot == holder:
            self.slot = None

    def clients(self, token: str) -> list[dict[str, Any]]:
        return [self.state()] if self.base is not None or any(x in ("checking", "bought") for x in self.lines) else []

    def observe(self, token: str, tenant_id: uuid.UUID, seen: int, written: bool) -> dict[str, Any]:
        self.observed.append((seen, written))
        if self.base is None:
            self.base, self.odd = max(seen - self._held_lines(), 1), None
        elif written or self.seen is None or seen == self.seen or seen in self.tried or seen == self.base + self._lines():
            self.odd = None
        elif self.held is None and self.odd == seen:
            self.held, self.odd = "hand_change", None
        elif self.held is None:
            self.odd = seen
            return {**self.state(), "odd": True}
        self.seen = seen
        covered = seen - self.base - self._held_lines()
        for i, x in enumerate(self.lines):
            if covered <= 0:
                break
            if x == "checking":
                self.lines[i], covered = "bought", covered - 1
        return self.state()

    def trying(self, token: str, tenant_id: uuid.UUID, count: int) -> bool:
        if self.base is None or self.held is not None or self.odd is not None:
            return False
        self.tried = ([count] + self.tried)[:5]
        return True

    def refuse_newest(self, token: str, tenant_id: uuid.UUID) -> int:   # one line per call, like the database
        for i in range(len(self.lines) - 1, -1, -1):
            if self.lines[i] == "checking":
                self.lines[i] = "failed"
                return 1
        return 0

    def hold(self, token: str, tenant_id: uuid.UUID, word: str | None) -> None:
        if self.held in (None, "client_mismatch"):
            self.held = word

    def report(self, token: str, tenant_id: uuid.UUID, word: str, detail: str) -> None:
        self.reports.append((word, detail))

    def touch(self, token: str, tenant_id: uuid.UUID) -> None:
        self.touched += 1


def make(fake: FakeVoicelink, store: Store, monkeypatch: pytest.MonkeyPatch) -> VoicelinkChannels:
    api = VoicelinkApi("u", "p", base_url=BASE_URL, client=httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(fake)))
    monkeypatch.setattr(api, "wallet", lambda: type("W", (), {"balance": fake.balance})())
    return VoicelinkChannels(api, store, enabled=True, wallet_floor_inr=500)


# ---------------------------------------------------------------------------------------------------------------------------------- the API's check before a charge (read only)
def test_the_check_before_a_charge_passes_and_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(channels=1)
    make(fake, Store(), monkeypatch).precheck(tenant_id=T, token="x")
    assert fake.updates == [], "the API never writes to VoiceLink"


@pytest.mark.parametrize(("kw", "reason"), [
    (dict(numbers=(SHOP, "918044449999")), "client_mismatch"),   # like 5879: the shop's number and another shop's
    (dict(numbers=()), "client_mismatch"),                       # like 5911: our client holds no number
    (dict(free=0), "no_free_channel"),
    (dict(balance=10.0), "wallet_low"),
])
def test_a_purchase_that_is_not_possible_is_refused_before_any_charge(kw: dict[str, Any], reason: str, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink(**kw)
    with pytest.raises(ChannelRefused) as err:
        make(fake, Store(), monkeypatch).precheck(tenant_id=T, token="x")
    assert err.value.reason == reason and fake.updates == []


def test_voicelink_not_answering_the_check_refuses_too(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeVoicelink()
    fake.fail_reads = 1
    with pytest.raises(ChannelRefused) as err:
        make(fake, Store(), monkeypatch).precheck(tenant_id=T, token="x")
    assert err.value.reason == "vendor_unavailable"


# ---------------------------------------------------------------------------------------------------------------------------------- the worker: one writer
def test_a_pass_saves_the_base_first_then_raises_to_wanted_and_the_line_works(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    make(fake, store, monkeypatch).run("w")
    assert store.observed[0] == (1, False) and store.base == 1, "the base was saved from the first read, before any write"
    (sent,) = fake.updates
    assert sent == {"first_name": "Asha", "last_name": "Rao", "username": "s19-abc", "email": "owner@example.test", "is_active": 1, "channel_count": 2, "negative_threshold": 0.0}
    for never in ("wallet_balance", "password", "phone", "wallet_bypass", "plan_type", "inbound_rate", "outbound_rate", "pulse_seconds"):
        assert never not in sent, never
    assert store.lines == ["bought"] and store.slot is None, "confirmed by the read-back; the slot is free again"


def test_every_minute_with_nothing_to_do_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    for _ in range(5):
        ch.run("w")
    assert len(fake.updates) == 1 and store.reports == []


def test_a_lost_answer_or_a_crash_after_the_write_comes_right_in_the_next_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    fake.fail_write = "timeout_after"   # VoiceLink applied it; we never heard (the same as the worker dying right after the write)
    ch = make(fake, store, monkeypatch)
    ch.run("w")
    assert store.lines == ["checking"] and fake.client["channels"]["allocated"] == 2
    ch.run("w")
    assert store.lines == ["bought"] and store.held is None and len(fake.updates) == 1, "the next read shows what we tried: confirmed, no second write, no hold"


def test_a_failed_read_while_checking_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    fake.fail_reads = 1
    make(fake, store, monkeypatch).run("w")
    assert fake.updates == [] and store.observed == [] and store.lines == ["checking"]


def test_two_purchases_in_a_row_are_one_write(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking", "checking"])
    make(fake, store, monkeypatch).run("w")
    assert [u["channel_count"] for u in fake.updates] == [3] and store.lines == ["bought", "bought"]


def test_not_enough_free_channels_refunds_the_newest_and_keeps_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1, free=1), Store(lines=["checking", "checking"])
    ch = make(fake, store, monkeypatch)
    ch.run("w")
    assert store.lines == ["checking", "failed"] and fake.updates == []
    ch.run("w")
    assert store.lines == ["bought", "failed"] and [u["channel_count"] for u in fake.updates] == [2]


def test_a_clear_refusal_of_the_write_refunds_the_newest_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    fake.fail_write = "422"
    make(fake, store, monkeypatch).run("w")
    assert store.lines == ["failed"] and fake.client["channels"]["allocated"] == 1


def test_a_late_change_after_the_refund_is_put_back_and_a_failed_put_back_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    fake.fail_write = "timeout_after"
    ch.run("w")                            # VoiceLink holds 2; we never heard
    store.lines = ["failed"]               # 15 minutes passed: the database refunded it (pgTAP K21)
    fake.fail_write = "503"
    ch.run("w")                            # the put-back fails
    assert fake.client["channels"]["allocated"] == 2
    ch.run("w")                            # and comes right on the next pass
    assert fake.client["channels"]["allocated"] == 1 and store.held is None


def test_lowering_never_goes_below_the_calls_going_on(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=3), Store(lines=["failed"], live=2)
    store.base, store.seen = 1, 3
    make(fake, store, monkeypatch).run("w")
    assert [u["channel_count"] for u in fake.updates] == [2], "two calls going on: down to 2, not 1"
    store.live = 0
    make(fake, store, monkeypatch).run("w")
    assert fake.client["channels"]["allocated"] == 1


def test_a_change_by_hand_stops_writing_and_tells_the_team(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    ch.run("w")
    fake.client["channels"]["allocated"] = 5   # raised by hand in the portal
    store.lines.append("checking")
    ch.run("w")
    assert store.held is None and len(fake.updates) == 1, "seen once: read again before deciding, and nothing written meanwhile"
    ch.run("w")
    assert store.held == "hand_change" and len(fake.updates) == 1 and [w for w, _ in store.reports] == ["hand_change"]


def test_a_client_that_holds_another_shops_number_is_held_and_never_written(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1, numbers=(SHOP, "918044449999")), Store(lines=["checking"])
    make(fake, store, monkeypatch).run("w")
    assert store.held == "client_mismatch" and store.base is None and fake.updates == [], "checked before the base is saved"
    assert [w for w, _ in store.reports] == ["client_mismatch"] and "9999" not in store.reports[0][1]
    fake.client["dids"] = [{"did_number": SHOP, "did_id": 0}]
    make(fake, store, monkeypatch).run("w")
    assert store.held is None and fake.client["channels"]["allocated"] == 2, "moved to its own client: written"


def test_other_fields_changing_with_the_count_are_told_by_name_only(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    fake.after_write = lambda f: f.client.update(email="changed@example.test", phone="+919999999999")
    make(fake, store, monkeypatch).run("w")
    ((word, detail),) = store.reports
    assert word == "other_fields" and "email" in detail and "phone" in detail and "changed@" not in detail and "9999" not in detail


def test_another_pass_running_means_this_one_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    store.slot = uuid.uuid4()
    make(fake, store, monkeypatch).run("w")
    assert fake.updates == [] and store.observed == []


def test_the_daily_comparison_reports_too_few_and_too_many_and_reads_only(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["bought"])
    store.base, store.seen = 1, 2   # the database believes 2 (settled, wanted 2); VoiceLink shows 1
    make(fake, store, monkeypatch).daily("w")
    assert [w for w, _ in store.reports] == ["too_few"] and fake.updates == [] and store.slot is None
    fake.client["channels"]["allocated"] = 4
    make(fake, store, monkeypatch).daily("w")
    assert [w for w, _ in store.reports][-1] == "too_many"


# ---------------------------------------------------------------------------------------------------------------------------------- the review of the one-writer design
class Counting(FakeVoicelink):
    def __init__(self, **kw: Any) -> None:
        super().__init__(**kw)
        self.list_reads = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/reseller/clients"):
            self.list_reads += 1
        return super().__call__(request)


def test_a_pass_reads_the_client_list_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = Counting(channels=1), Store(lines=["bought"])
    store.base, store.seen = 1, 2
    fake.client["channels"]["allocated"] = 2
    make(fake, store, monkeypatch).run("w")
    assert fake.list_reads == 1 and fake.updates == []


def test_refunds_after_15_minutes_happen_even_when_voicelink_cannot_be_read(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    fake.fail_reads, store.expire_due = 5, True
    make(fake, store, monkeypatch).run("w")
    assert store.lines == ["failed"] and fake.updates == []


def test_an_unknown_pool_is_never_taken_for_an_empty_one(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    monkeypatch.setattr(ch._api, "free_channels", lambda: None)
    ch.run("w")
    assert store.lines == ["checking"] and fake.updates == [], "unknown: keep checking, refund nothing"


def test_a_paid_working_line_short_with_an_empty_pool_tells_the_team_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1, free=0), Store(lines=["bought"])
    store.base, store.seen = 1, 2   # it held 2; something took one away
    store.tried = [1]
    make(fake, store, monkeypatch).run("w")
    assert [w for w, _ in store.reports] == ["pool_empty"] and fake.updates == []


def test_a_clear_refusal_that_is_not_about_channels_refunds_too(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    real = fake.__call__

    def refuse(request: httpx.Request) -> httpx.Response:
        if "/reseller/client/update/" in request.url.path:
            return httpx.Response(400, json={"status": False, "message": "Email already taken."})
        return real(request)

    api = VoicelinkApi("u", "p", base_url=BASE_URL, client=httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(refuse)))
    monkeypatch.setattr(api, "wallet", lambda: type("W", (), {"balance": 5000.0})())
    VoicelinkChannels(api, store, enabled=True, wallet_floor_inr=500).run("w")
    assert store.lines == ["failed"] and [w for w, _ in store.reports] == ["vendor_refused"]


def test_a_pass_stops_when_its_time_is_up() -> None:
    """The next pass starts with the shops read longest ago (the database orders extra_channel_clients by channel_seen_at, proven in pgTAP), so later shops are reached."""
    seen: list[str] = []
    clock = [0.0]
    ids = [str(uuid.UUID(int=i + 1)) for i in range(3)]

    class Many:
        def expire(self, token: str) -> int:
            return 0

        def slot_take(self, token: str, name: str, holder: uuid.UUID, seconds: int) -> bool:
            return True

        def slot_done(self, token: str, name: str, holder: uuid.UUID) -> None:
            return None

        def clients(self, token: str) -> list[dict[str, Any]]:
            return [{"tenant_id": t, "client_id": 9000 + i, "numbers": [SHOP]} for i, t in enumerate(ids)]

        def hold(self, token: str, tenant_id: uuid.UUID, word: str | None) -> None:
            seen.append(str(tenant_id))
            clock[0] += 61   # each shop takes longer than a whole pass

        def report(self, token: str, tenant_id: uuid.UUID, word: str, detail: str) -> None:
            return None

    class Api:
        def client_profiles(self) -> dict[int, Any]:
            return {1: None}   # a non-empty list in which our shops are missing: each one is held (the cheapest step to count)

        def free_channels(self) -> int:
            return 2

    ch = VoicelinkChannels(Api(), Many(), enabled=True, clock=lambda: clock[0])  # type: ignore[arg-type]
    ch.run("w")
    assert seen == ids[:1], "the first shop took longer than the whole pass: it stopped before the second"


def test_the_daily_comparison_skips_a_shop_being_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["bought", "checking"])
    store.base, store.seen = 1, 1
    make(fake, store, monkeypatch).daily("w")
    assert store.reports == []


def test_the_fake_provider_settles_lines_in_staging() -> None:
    from app.extra_lines.channel import FakeChannels

    store = Store(lines=["checking"])
    FakeChannels(store=store).run("w")
    assert store.lines == ["bought"] and store.base == 1


def test_an_empty_client_list_is_a_failed_read_not_every_client_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    monkeypatch.setattr(ch._api, "client_profiles", lambda: {})
    ch.run("w")
    assert store.held is None and store.reports == [] and fake.updates == []


def test_a_change_in_the_portal_just_before_the_write_is_never_overwritten(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    real = ch._api.client_profiles

    def then_changed() -> Any:
        got = real()
        fake.client["channels"]["allocated"] = 3   # someone raised it in the portal right after our list read
        return got

    monkeypatch.setattr(ch._api, "client_profiles", then_changed)
    ch.run("w")
    assert fake.updates == [] and fake.client["channels"]["allocated"] == 3


def test_a_paid_line_short_for_an_hour_tells_the_team(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=2), Store(lines=["bought"])
    store.base, store.seen, store.short_minutes = 1, 2, 61
    make(fake, store, monkeypatch).run("w")
    assert [w for w, _ in store.reports] == ["too_few"]


def test_refunds_after_15_minutes_happen_with_the_switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking", "checking"])
    store.expire_due = True
    api = VoicelinkApi("u", "p", base_url=BASE_URL, client=httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(fake)))
    VoicelinkChannels(api, store, enabled=False).run("w")
    assert store.lines == ["failed", "failed"] and fake.updates == [], "both refunded, one per call; nothing written"


def test_a_wallet_balance_that_moves_by_itself_never_blocks_a_write(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)
    real = ch._api.client_profiles

    def calls_meanwhile() -> Any:
        got = real()
        fake.client["wallet"]["balance"] = -3.5   # a call was charged between our two reads
        return got

    monkeypatch.setattr(ch._api, "client_profiles", calls_meanwhile)
    ch.run("w")
    assert [u["channel_count"] for u in fake.updates] == [2]


def test_the_switched_off_worker_never_fails_before_the_migration_and_stays_quiet(caplog: pytest.LogCaptureFixture) -> None:
    from types import SimpleNamespace

    from app.extra_lines.wiring import build_extra_lines_pass

    run = build_extra_lines_pass(SimpleNamespace(extra_lines=False, voicelink_channel_buy=False), "https://db.invalid/rest/v1", "anon")  # type: ignore[arg-type]
    assert run is not None
    caplog.set_level("INFO")
    assert run("t") == 0 and run("t") == 0, "the function is missing (or the database unreachable): nothing fails"
    assert sum("expire_unavailable" in r.getMessage() for r in caplog.records) == 1, "said once per process, not every minute"


def test_a_lowering_that_never_works_for_an_hour_tells_the_team(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["bought"])
    store.base, store.seen, store.over_minutes = 1, 2, 61
    fake.client["channels"]["allocated"] = 2
    make(fake, store, monkeypatch).run("w")
    assert [w for w, _ in store.reports] == ["too_many"]


def test_a_shop_whose_step_fails_is_touched_so_it_does_not_stay_first(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, store = FakeVoicelink(channels=1), Store(lines=["checking"])
    ch = make(fake, store, monkeypatch)

    def broken(*_: Any) -> Any:
        raise RuntimeError("database down")

    monkeypatch.setattr(store, "observe", broken)
    ch.run("w")
    assert store.touched == 1 and fake.updates == []
