# ruff: noqa: E501
"""The worker's VoiceLink supply (18 Dec 2026) against a FAKE VoiceLink and a fake database: renewal alerts, the guarded fallback payment, the channel supply and its caps. Nothing here talks to a real service."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

import httpx

from app.billing.mail import FakeEmailSender
from app.config import Settings
from app.telephony import voicelink_renew as vr
from app.telephony.channel_stock import ChannelBuySettings
from app.telephony.voicelink_api import VoicelinkApi
from app.voicelink_supply import (
    ChannelSupply,
    ChannelSupplySettings,
    Renewals,
    RenewalSettings,
    Team,
    build_voicelink_supply,
)

DAY = datetime(2026, 12, 29, 8, 0, tzinfo=UTC)   # the DIDs below expire on 31 Dec: two days from here


def clock(day: datetime = DAY) -> Any:
    return lambda: day


class FakeVoiceLink:
    """The renewal list, the renewal summary and confirm, the wallet, the channel order, and a log of every call."""

    def __init__(self, *, balance: float = 4000.0, auto_renew: bool = False, cost: float = 299.0, free_channels: int = 5, summary_total: float | None = None, summary_ids: tuple[list[int], list[int]] | None = None,
                 confirm_fails: bool = False, channel_total: float = 99.0) -> None:
        self.balance, self.auto_renew, self.cost, self.free, self.confirm_fails, self.channel_total = balance, auto_renew, cost, free_channels, confirm_fails, channel_total
        self.summary_total, self.summary_ids = summary_total, summary_ids
        self.asked = 0
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        def ok(data: Any) -> httpx.Response:
            return httpx.Response(200, json={"data": data, "status": True})


        body = json.loads(request.content) if request.content else {}
        path = request.url.path.split("/api/v1")[-1]
        self.calls.append((request.method, path, body))
        if path == "/auth/login":
            return ok({"access_token": "t"})
        if path == "/reseller/profile":
            return ok({"wallet": {"balance": self.balance, "currency": "INR"}, "channels": {"available": self.free}})
        if path == "/reseller/renew/list":
            return ok({
                "dids": [{"did_id": 5, "purchase_id": 12, "months": 1, "auto_renew": self.auto_renew, "did_number": "+919429390517", "old_expiry": "31 Dec 2026", "new_expiry": "31 Jan 2027", "renewal_cost": self.cost}],
                "channels": [{"purchase_id": 8, "months": 1, "auto_renew": self.auto_renew, "old_expiry": "31 Dec 2026", "new_expiry": "31 Jan 2027", "renewal_cost": 99, "channel_count": 1}],
            })
        if path == "/reseller/renew/summary":
            dids, chans = self.summary_ids if self.summary_ids is not None else (body["did_purchase_ids"], body["channel_purchase_ids"])
            total = self.summary_total if self.summary_total is not None else self.cost + 99
            return ok({"total": total, "wallet_balance": self.balance, "did_items": [{"purchase_id": i} for i in dids], "channel_items": [{"purchase_id": i} for i in chans]})
        if path == "/reseller/renew/confirm":
            return httpx.Response(500) if self.confirm_fails else ok({"total": 398, "order_id": 25, "order_number": "RNW-1", "did_count": 1, "channel_count": 1})
        if path == "/reseller/purchase/add-channel":
            self.asked = int(body["channel_count"])
            return ok({"order_id": 77, "channel_total": self.channel_total * self.asked})
        if path.startswith("/reseller/purchase/summary/"):
            return ok({"total": self.channel_total * self.asked, "did_count": 0, "channel_count": self.asked, "wallet_balance": self.balance})
        if path == "/reseller/purchase/confirm":
            return ok({"order_number": "ORD-9", "total": self.channel_total})
        return httpx.Response(404)

    def api(self) -> VoicelinkApi:
        return VoicelinkApi("u", "p", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(self.handler)))

    def paths(self) -> list[str]:
        return [p for _, p, _ in self.calls]


class FakeRpc:
    """The database side the job talks to: the alerts it raises, the waiting businesses, the purchase counts."""

    def __init__(self, *, long_waits: list[str] | None = None, today: int = 0, month: int = 0) -> None:
        self.long_waits, self.today, self.month = long_waits or [], today, month
        self.raised: list[dict[str, Any]] = []
        self.notes: list[int] = []
        self.claimed: set[str] = set()   # the day's passes the database has handed out (one row per kind and day)
        self.claim_fails = False
        self.slot_taken = False   # the channel pass's 15-minute slot already claimed by another start
        self.slot_once = False    # True: the first claim takes the slot (later starts in the slot get False)
        self.slot_fails = False

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        if function == "scheduler_line_waits_long":
            return {"waiting": len(self.long_waits), "long": self.long_waits}
        if function == "scheduler_channel_buy_stats":
            return {"today": self.today, "month_channels": self.month}
        if function == "ops_alert_recipients":
            return {"emails": ["owner@stack19.test"]}
        raise AssertionError(function)

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        if function == "scheduler_voicelink_alert_raise":
            self.raised.append(args)
            return True
        if function == "scheduler_voicelink_slot_claim":
            if self.slot_fails:
                raise RuntimeError("the database cannot be asked")
            taken = self.slot_taken
            self.slot_taken = self.slot_taken or self.slot_once
            return not taken
        if function == "scheduler_voicelink_pass_claim":
            if self.claim_fails:
                raise RuntimeError("the database cannot be asked")
            first = args["p_kind"] not in self.claimed
            self.claimed.add(args["p_kind"])
            return first
        if function == "scheduler_channel_buy_note":
            self.notes.append(args["p_channels"])
            self.today += 1
            self.month += args["p_channels"]
            return None
        raise AssertionError(function)

    def words(self) -> list[str]:
        return [a["p_kind"] for a in self.raised]


def renewals(fake: FakeVoiceLink, rpc: FakeRpc, mode: str = "alert", *, claim: bool = False, **kw: float) -> tuple[Renewals, FakeEmailSender]:
    sender = FakeEmailSender()
    team = Team(rpc, sender, clock())
    return Renewals(fake.api(), RenewalSettings(mode=mode, **kw), team, clock(), rpc if claim else None), sender


# ---------------------------------------------------------------------------------------------------------------- the reads
def test_the_renewal_list_is_read_with_its_flags_and_dates() -> None:
    fake = FakeVoiceLink(auto_renew=False)
    items = vr.renewable_items(fake.api())
    assert [(i.kind, i.purchase_id, i.expiry, i.auto_renew, i.cost_inr, i.last4) for i in items] == [("did", 12, date(2026, 12, 31), False, 299.0, "0517"), ("channel", 8, date(2026, 12, 31), False, 99.0, "")]


def test_both_date_forms_of_voicelink_parse_and_a_surprise_is_none() -> None:
    assert vr.parse_date("31 Mar 2026") == date(2026, 3, 31) and vr.parse_date("2026-03-31") == date(2026, 3, 31) and vr.parse_date("2026-03-31T00:00:00.000000Z") == date(2026, 3, 31)
    assert vr.parse_date("soon") is None and vr.parse_date(None) is None


def test_evaluate_uses_closed_words_and_counts_only() -> None:
    items = [vr.Renewable("did", 1, date(2026, 12, 31), False, 299.0), vr.Renewable("channel", 2, date(2027, 2, 1), True, 99.0)]
    words = {f.word: f.count for f in vr.evaluate(items, 5000.0, date(2026, 12, 29), 500.0)}
    assert words == {"auto_renew_off": 1, "expires_soon": 1}, "a rich wallet: only the flag and the date"
    poor = {f.word: f.count for f in vr.evaluate(items, 700.0, date(2026, 12, 29), 500.0)}
    assert poor == {"auto_renew_off": 1, "expires_soon": 1, "wallet_short_10d": 1, "wallet_short_3d": 1, "wallet_short_next": 2}
    assert vr.evaluate(items, 5000.0, date(2026, 12, 1), 500.0) == [], "nothing is near"


# ---------------------------------------------------------------------------------------------------------------- the daily alerts
def test_alert_mode_tells_the_team_and_pays_nothing() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, sender = renewals(fake, rpc, "alert")
    assert job.run("tok") == 2
    assert rpc.words() == ["auto_renew_off", "expires_soon"]
    assert all(a["p_severity"] == "warn" for a in rpc.raised)
    assert "/reseller/renew/confirm" not in fake.paths() and "/reseller/renew/summary" not in fake.paths()
    assert len(sender.sent) == 2 and all("0517" not in m.body and "919429390517" not in m.body for m in sender.sent), "counts only: never a number"


def test_a_pass_runs_once_a_day_and_the_same_word_is_told_once() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, sender = renewals(fake, rpc, "alert")
    job.run("tok")
    reads = len(fake.calls)
    assert job.run("tok") == 0 and len(fake.calls) == reads, "a second call the same day changes nothing and asks VoiceLink nothing"
    assert len(rpc.raised) == 2 and len(sender.sent) == 2


def test_the_flag_on_means_no_alert_about_it() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=True), FakeRpc()
    job, _ = renewals(fake, rpc, "alert")
    job.run("tok")
    assert "auto_renew_off" not in rpc.words()


def test_a_short_wallet_is_a_loud_alert_and_says_the_owner_pays() -> None:
    fake, rpc = FakeVoiceLink(balance=800.0, auto_renew=True), FakeRpc()
    job, sender = renewals(fake, rpc, "alert")
    job.run("tok")
    assert {"wallet_short_3d", "wallet_short_10d", "wallet_short_next"} <= set(rpc.words())
    severe = [a for a in rpc.raised if a["p_kind"] == "wallet_short_3d"]
    assert severe and severe[0]["p_severity"] == "over"
    assert any("only the owner makes" in m.body for m in sender.sent)


def test_off_does_nothing_at_all() -> None:
    fake, rpc = FakeVoiceLink(), FakeRpc()
    job, _ = renewals(fake, rpc, "off")
    assert job.run("tok") == 0 and fake.calls == []


# ---------------------------------------------------------------------------------------------------------------- the guarded payment
def test_renew_mode_pays_exactly_the_purchases_it_priced() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    confirms = [b for _, p, b in fake.calls if p == "/reseller/renew/confirm"]
    assert confirms == [{"did_purchase_ids": [12], "channel_purchase_ids": [8], "renew_for_client": True}]
    assert fake.paths().index("/reseller/renew/summary") < fake.paths().index("/reseller/renew/confirm"), "priced first"
    assert "renewed" in rpc.words()


def test_a_flag_that_is_on_is_never_paid_by_us() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=True), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths()


def test_nothing_is_paid_when_the_summary_prices_something_else() -> None:
    fake, rpc = FakeVoiceLink(summary_ids=([12, 99], [8])), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths() and "renew_unexpected" in rpc.words()


def test_nothing_is_paid_above_the_limit_for_one_renewal() -> None:
    fake, rpc = FakeVoiceLink(summary_total=5000.0), FakeRpc()
    job, _ = renewals(fake, rpc, "renew", max_inr=1000.0)
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths() and "renew_too_dear" in rpc.words()


def test_the_wallet_floor_stops_a_payment() -> None:
    fake, rpc = FakeVoiceLink(balance=700.0), FakeRpc()   # 700 - 398 = 302 < 500
    job, _ = renewals(fake, rpc, "renew", wallet_floor_inr=500.0)
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths() and "renew_wallet_low" in rpc.words()
    assert [a["p_severity"] for a in rpc.raised if a["p_kind"] == "renew_wallet_low"] == ["over"]


def test_a_refused_payment_is_told_and_not_retried_the_same_day() -> None:
    fake, rpc = FakeVoiceLink(confirm_fails=True), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    job.run("tok")
    assert [p for p in fake.paths() if p == "/reseller/renew/confirm"] == ["/reseller/renew/confirm"] and "renew_failed" in rpc.words()


def test_a_list_that_cannot_be_read_is_told_and_pays_nothing() -> None:
    fake, rpc = FakeVoiceLink(), FakeRpc()

    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"access_token": "t"}}) if request.url.path.endswith("/auth/login") else httpx.Response(500)

    api = VoicelinkApi("u", "p", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(broken)))
    team = Team(rpc, FakeEmailSender(), clock())
    assert Renewals(api, RenewalSettings(mode="renew"), team, clock()).run("tok") == 1 and rpc.words() == ["read_failed"]
    assert fake.calls == []


# ---------------------------------------------------------------------------------------------------------------- channels
def channels(fake: FakeVoiceLink, rpc: FakeRpc, *, buy: bool = True, min_free: int = 2, monthly_max: int = 3) -> tuple[ChannelSupply, FakeEmailSender]:
    sender = FakeEmailSender()
    team = Team(rpc, sender, clock())
    settings = ChannelSupplySettings(buy=ChannelBuySettings(enabled=buy, max_total_inr=200.0, wallet_floor_inr=500.0), min_free=min_free, monthly_max=monthly_max)
    return ChannelSupply(fake.api(), rpc, settings, team, clock()), sender


def test_plenty_of_free_channels_buys_nothing() -> None:
    fake, rpc = FakeVoiceLink(free_channels=5), FakeRpc()
    job, _ = channels(fake, rpc)
    assert job.run("tok") == 0 and "/reseller/purchase/add-channel" not in fake.paths()


def test_a_low_pool_buys_the_missing_channels_within_the_caps() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc()
    job, sender = channels(fake, rpc, min_free=2)
    job.run("tok")
    assert rpc.notes == [2], "two missing, two bought"
    assert "channels_bought" in rpc.words() and sender.sent
    assert fake.paths().index("/reseller/purchase/add-channel") < fake.paths().index("/reseller/purchase/confirm")


def test_one_purchase_a_day_even_when_the_pool_is_still_low() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc()
    job, _ = channels(fake, rpc)
    job.run("tok")
    job.run("tok")
    assert rpc.notes == [2], "the second pass the same day buys nothing (the count comes from the database)"
    assert [p for p in fake.paths() if p == "/reseller/purchase/confirm"] == ["/reseller/purchase/confirm"]


def test_the_monthly_cap_is_counted_from_the_database_and_never_exceeded() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc(month=2)
    job, _ = channels(fake, rpc, min_free=3, monthly_max=3)
    job.run("tok")
    assert rpc.notes == [1], "three are missing but only one is left in the month"
    fake2, rpc2 = FakeVoiceLink(free_channels=0), FakeRpc(month=3)
    job2, _ = channels(fake2, rpc2, monthly_max=3)
    job2.run("tok")
    assert rpc2.notes == [] and "channels_capped" in rpc2.words() and "/reseller/purchase/confirm" not in fake2.paths()


def test_a_waiting_business_buys_one_channel_even_when_the_pool_looks_fine() -> None:
    fake, rpc = FakeVoiceLink(free_channels=5), FakeRpc(long_waits=["11111111-1111-1111-1111-111111111111"])
    job, _ = channels(fake, rpc)
    job.run("tok")
    assert rpc.notes == [1]
    assert rpc.words() == ["channels_bought"] and all("1111" not in a["p_detail"] for a in rpc.raised), "no business id in any alert"


def test_the_waiting_alert_is_not_raised_here() -> None:
    fake, rpc = FakeVoiceLink(free_channels=5), FakeRpc(long_waits=["x"])
    job, _ = channels(fake, rpc, buy=False)
    assert job.run("tok") == 0 and rpc.raised == [], "its own alert comes from the database (channel_wait_long)"


def test_with_buying_off_nothing_is_bought() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc()
    job, _ = channels(fake, rpc, buy=False)
    job.run("tok")
    assert "/reseller/purchase/add-channel" not in fake.paths() and rpc.notes == []


def test_a_purchase_above_the_price_cap_is_stopped_and_told() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0, channel_total=400.0), FakeRpc()
    job, _ = channels(fake, rpc)
    job.run("tok")
    assert rpc.notes == [] and rpc.words() == ["channels_refused"] and "/reseller/purchase/confirm" not in fake.paths()


def test_a_purchase_that_leaves_the_wallet_short_for_next_month_is_told() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0, balance=850.0), FakeRpc()   # 850 leaves 652 after the purchase (above the floor), but no room for another month of 299 + 99
    job, _ = channels(fake, rpc)
    job.run("tok")
    assert "channels_bought" in rpc.words() and "wallet_short_next" in rpc.words()


# ---------------------------------------------------------------------------------------------------------------- the settings and the build
def settings(**env: Any) -> Settings:
    return Settings(_env_file=None, **env)  # type: ignore[call-arg]


def test_everything_is_off_by_default() -> None:
    s = settings()
    assert s.voicelink_renewals == "off" and s.voicelink_channel_supply is False and s.voicelink_channel_buy is False
    assert build_voicelink_supply(s, "http://rest", "anon", FakeEmailSender()) is None


def test_a_typo_in_the_renewals_switch_stops_the_start() -> None:
    import pytest

    with pytest.raises(ValueError):
        settings(voicelink_renewals="yes")


def test_two_starts_of_the_worker_in_one_day_make_exactly_one_pass() -> None:
    """The production worker is a job started every minute: each start is a new process with an empty in-memory mark; the database hands the day's pass to one of them."""
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    first, _ = renewals(fake, rpc, "alert", claim=True)
    assert first.run("tok") == 2
    reads = len(fake.calls)
    assert reads > 0
    for _ in range(5):   # five more minutes, five new processes
        later, _ = renewals(fake, rpc, "alert", claim=True)
        assert later.run("tok") == 0
    assert len(fake.calls) == reads, "no later start asks VoiceLink anything"
    assert len(rpc.raised) == 2 and rpc.claimed == {"renewals"}


def test_a_database_that_cannot_be_asked_means_no_pass_never_a_read_every_minute() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.claim_fails = True
    job, _ = renewals(fake, rpc, "renew", claim=True)
    assert job.run("tok") == 0 and fake.calls == [] and rpc.raised == []


def test_it_stays_off_without_the_voicelink_login() -> None:
    assert build_voicelink_supply(settings(voicelink_renewals="alert"), "http://rest", "anon", FakeEmailSender()) is None


def test_the_built_pass_runs_both_jobs_and_survives_a_quiet_day() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=True, free_channels=5), FakeRpc()
    run = build_voicelink_supply(settings(voicelink_renewals="alert", voicelink_channel_supply=True), "http://rest", "anon", FakeEmailSender(), api=fake.api(), rpc=rpc, now=clock())
    assert run is not None
    assert run("tok") == 1, "only the date alert: the flag is on, the wallet is rich, the pool is full"
    assert rpc.words() == ["expires_soon"]


def test_the_channel_pass_runs_once_per_15_minute_slot_across_worker_starts() -> None:
    """19 Dec 2026: the worker starts every minute; the channel pass may read VoiceLink only once per 15-minute slot (the database keeps the slot)."""
    fake, rpc = FakeVoiceLink(auto_renew=True, free_channels=0), FakeRpc()
    rpc.slot_once = True
    first, _ = channels(fake, rpc)
    first.run("tok")
    reads = len(fake.calls)
    assert reads > 0
    for _ in range(14):   # the other 14 starts of the same slot
        later, _ = channels(fake, rpc)
        assert later.run("tok") == 0
    assert len(fake.calls) == reads, "no later start in the slot asks VoiceLink anything"


def test_a_channel_claim_that_cannot_be_made_means_no_pass() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=True, free_channels=0), FakeRpc()
    rpc.slot_fails = True
    job, _ = channels(fake, rpc)
    assert job.run("tok") == 0 and fake.calls == [] and rpc.notes == []


def test_the_purchases_in_a_day_are_a_setting_that_is_one_by_default() -> None:
    from app.config import Settings

    assert Settings().voicelink_channel_buys_per_day == 1 and ChannelSupplySettings(buy=ChannelBuySettings()).buys_per_day == 1
    for allowed, bought in ((0, 0), (1, 1), (2, 2)):
        fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc()
        run = build_voicelink_supply(Settings(voicelink_channel_supply=True, voicelink_channel_buy=True, voicelink_channel_min_free=1, voicelink_channel_monthly_max=9, voicelink_channel_buys_per_day=allowed), "https://db.test", "anon", FakeEmailSender(), api=fake.api(), rpc=rpc, now=clock())
        assert run is not None
        for _ in range(4):
            run("tok")
        assert rpc.notes == [1] * bought, allowed


def test_the_monthly_limit_still_holds_with_more_purchases_a_day() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc(month=2)
    team = Team(rpc, FakeEmailSender(), clock())
    job = ChannelSupply(fake.api(), rpc, ChannelSupplySettings(buy=ChannelBuySettings(enabled=True, max_total_inr=200.0, wallet_floor_inr=500.0), min_free=1, monthly_max=3, buys_per_day=5), team, clock())
    for _ in range(3):
        job.run("tok")
    assert rpc.notes == [1] and "channels_capped" in rpc.words()


# ---------------------------------------------------------------------------------------------------------------- 10 lines for a shop: orders of what the price cap allows (24 Dec 2026)
def pool(fake: FakeVoiceLink, rpc: FakeRpc, *, min_free: int = 9, a_day: int = 5, a_month: int = 20) -> ChannelSupply:
    buy = ChannelBuySettings(enabled=True, max_total_inr=200.0, wallet_floor_inr=500.0)
    return ChannelSupply(fake.api(), rpc, ChannelSupplySettings(buy=buy, min_free=min_free, monthly_max=a_month, buys_per_day=a_day), Team(rpc, FakeEmailSender(), clock()), clock())


def test_a_need_of_nine_is_bought_the_same_day_two_at_a_time_under_the_200_rupee_cap() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc()   # 99 rupees a channel: three are 297, two are 198
    job = pool(fake, rpc)
    for _ in range(7):   # seven 15-minute slots of one day
        before = len(rpc.notes)
        job.run("tok")
        fake.free += sum(rpc.notes[before:])   # what was bought is in the pool
    assert rpc.notes == [2, 2, 2, 2, 1] and fake.free == 9, "five orders, all nine"
    assert "channels_refused" not in rpc.words()
    assert len([p for p in fake.paths() if p == "/reseller/purchase/confirm"]) == 5, "the drafts of three were never paid"


def test_one_channel_dearer_than_the_cap_is_still_refused() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0, channel_total=201.0), FakeRpc()
    pool(fake, rpc).run("tok")
    assert rpc.notes == [] and rpc.words() == ["channels_refused"] and "/reseller/purchase/confirm" not in fake.paths()


def test_a_first_month_that_is_cheaper_still_buys_three() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0, channel_total=19.8), FakeRpc()   # bought late in the month: only the rest of it is charged
    pool(fake, rpc).run("tok")
    assert rpc.notes == [3]


def test_a_mistake_stops_at_twenty_a_month() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0, balance=50_000.0), FakeRpc()   # the pool never fills
    job = pool(fake, rpc, a_day=10)
    for _ in range(40):
        job.run("tok")
        rpc.today = 0   # the next day
    assert sum(rpc.notes) == 20 and "channels_capped" in rpc.words()


def test_the_days_orders_used_up_with_nobody_served_tells_the_team_once() -> None:
    for free, waits, told in ((0, [], True), (1, ["11111111-1111-1111-1111-111111111111"], True), (1, [], False)):
        fake, rpc, sender = FakeVoiceLink(free_channels=free), FakeRpc(today=5, long_waits=waits), FakeEmailSender()
        buy = ChannelBuySettings(enabled=True, max_total_inr=200.0, wallet_floor_inr=500.0)
        job = ChannelSupply(fake.api(), rpc, ChannelSupplySettings(buy=buy, min_free=2, monthly_max=20, buys_per_day=5), Team(rpc, sender, clock()), clock())
        job.run("tok")
        job.run("tok")
        assert rpc.words() == (["channels_capped"] if told else []) and len(sender.sent) == int(told), (free, waits)
        assert rpc.notes == [] and "/reseller/purchase/add-channel" not in fake.paths()
        assert all("1111" not in a["p_detail"] and "Today's channel orders are used up" in a["p_detail"] and a["p_severity"] == "over" for a in rpc.raised)


def test_the_months_limit_keeps_its_own_words() -> None:
    fake, rpc = FakeVoiceLink(free_channels=0), FakeRpc(month=20)
    pool(fake, rpc).run("tok")
    assert rpc.words() == ["channels_capped"] and "this month" in rpc.raised[0]["p_detail"]
