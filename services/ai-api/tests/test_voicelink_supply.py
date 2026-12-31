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
                "dids": [{"did_id": 5, "purchase_id": 12, "months": 1, "auto_renew": self.auto_renew, "did_number": "+919000000517", "old_expiry": "31 Dec 2026", "new_expiry": "31 Jan 2027", "renewal_cost": self.cost}],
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
        self.alert_keys: dict[str, set[str]] = {}
        self.notes: list[int] = []
        self.claimed: set[str] = set()   # the day's passes the database has handed out (one row per kind and day)
        self.claim_fails = False
        self.slot_taken = False   # the channel pass's 15-minute slot already claimed by another start
        self.slot_once = False    # True: the first claim takes the slot (later starts in the slot get False)
        self.slot_fails = False
        self.gate: dict[str, bool] | None = None   # number or "ch:<id>" -> renew; None = every item has a paying customer
        self.own_cost: set[str] = set()
        self.gate_fails = False
        self.gate_asks: list[dict[str, Any]] = []
        self.renewed: list[dict[str, Any]] = []
        self.month_paid = 0.0
        self.items: dict[tuple[int, str, str], str] = {}   # (purchase id, kind, end) -> pending | paid | unknown (the DB's ledger)
        self.mailed: list[str] = []
        self.amounts: dict[tuple[int, str, str], float] = {}
        self.lease: str | None = None
        self.ends: list[dict[str, Any]] = []
        self.alert_days: set[str] = set()   # (kind) raised today: the DB says new only once a day
        self.alert_counts: dict[str, int] = {}
        self.stale_paid = True
        self.tenant_of: dict[str, str] = {}   # number -> the business the gate names (default: one business for all)

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        if function == "scheduler_line_waits_long":
            return {"waiting": len(self.long_waits), "long": self.long_waits}
        if function == "scheduler_channel_buy_stats":
            return {"today": self.today, "month_channels": self.month}
        if function == "ops_alert_recipients":
            return {"emails": ["owner@stack19.test"]}
        if function == "scheduler_voicelink_renew_gate":
            if self.gate_fails:
                raise RuntimeError("the database cannot be asked")
            self.gate_asks.append(args)
            g = self.gate
            return {"dids": [{"number": d["number"], "renew": True if g is None else g.get(d["number"], False), "why": "paid" if g is None or g.get(d["number"]) else "not_paid",
                              "own_cost": d["number"] in self.own_cost, "tenant_id": self.tenant_of.get(d["number"], "t-a")} for d in args["p_dids"]],
                    "channels": [{"purchase_id": c["purchase_id"], "renew": True if g is None else g.get(f"ch:{c['purchase_id']}", False), "why": "x"} for c in args["p_channels"]]}
        if function == "scheduler_voicelink_renewal_paid":
            self.renewed.append(args)
            self.month_paid += float(args["p_total_inr"])
            for pid, kind, end in zip(args["p_purchase_ids"], args["p_kinds"], args["p_expiries"], strict=True):
                self.items[(pid, kind, end)] = "paid"
            return {"own_cost": len(args["p_own_numbers"])}
        if function == "scheduler_voicelink_renewal_begin":
            pay, already = [], []
            not_applied = 0
            for x in args["p_items"]:
                key = (x["purchase_id"], x["kind"], x["expiry"])
                if key in self.items:
                    already.append({"purchase_id": x["purchase_id"], "kind": x["kind"]})
                    not_applied += int(self.items[key] == "paid" and self.stale_paid)
                else:
                    self.items[key] = "pending"
                    self.amounts[key] = float(x.get("amount_inr") or 0)
                    pay.append({"purchase_id": x["purchase_id"], "kind": x["kind"]})
            return {"pay": pay, "already": already, "unknown": sum(1 for v in self.items.values() if v == "unknown"), "not_applied": not_applied}
        raise AssertionError(function)

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        if function == "scheduler_voicelink_alert_raise":
            self.raised.append(args)
            kind, n = args["p_kind"], args.get("p_count")
            seen = self.alert_keys.setdefault(kind, set())
            new_keys = set(args.get("p_keys") or []) - seen   # (9) as the database: an item not told about today makes it new
            first = kind not in self.alert_days or (n is not None and n > self.alert_counts.get(kind, 0)) or kind not in self.mailed or bool(new_keys)
            seen |= new_keys
            self.alert_days.add(kind)
            if n is not None:
                self.alert_counts[kind] = max(n, self.alert_counts.get(kind, 0))
            return first
        if function == "scheduler_voicelink_slot_claim" and args.get("p_kind") == "renewals":   # (31 Dec 2026) the renewal pass: one an hour
            if self.claim_fails:
                raise RuntimeError("the database cannot be asked")
            first = "renewals" not in self.claimed
            self.claimed.add("renewals")
            return first
        if function == "scheduler_voicelink_renewal_month":   # paid + written down (pending / unknown), as the database counts it (review 3 A)
            return self.month_paid + sum(self.amounts.get(k, 0.0) for k, v in self.items.items() if v in ("pending", "unknown"))
        if function == "scheduler_voicelink_lease":
            if self.lease is not None and self.lease != args["p_token"]:
                return False
            self.lease = args["p_token"]
            return True
        if function == "scheduler_voicelink_lease_end":
            if self.lease == args["p_token"]:
                self.lease = None
            return None
        if function == "scheduler_voicelink_expiries_set":
            self.ends.extend(args["p_items"])
            return len(args["p_items"])
        if function in ("scheduler_voicelink_renewal_cancel", "scheduler_voicelink_renewal_unknown"):
            for pid, kind, end in zip(args["p_purchase_ids"], args["p_kinds"], args["p_expiries"], strict=True):
                if self.items.get((pid, kind, end)) == "pending":
                    if function.endswith("cancel"):
                        del self.items[(pid, kind, end)]
                    else:
                        self.items[(pid, kind, end)] = "unknown"
            return 1
        if function == "scheduler_voicelink_renewal_known":   # (money check 4) asked before pricing
            return [{"purchase_id": x["purchase_id"], "kind": x["kind"], "state": self.items[(x["purchase_id"], x["kind"], x["expiry"])]}
                    for x in args["p_items"] if (x["purchase_id"], x["kind"], x["expiry"]) in self.items]
        if function == "scheduler_voicelink_alert_mailed":
            self.mailed.append(args["p_kind"])
            return None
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
    kw.setdefault("month_max_inr", 100000.0)
    # a fixed clock: the real one counts from the start of the process, and a long test run is older than one worker job
    return Renewals(fake.api(), RenewalSettings(mode=mode, **kw), team, clock(), rpc, seconds_left=lambda: 120.0), sender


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
    assert len(sender.sent) == 2 and all("0517" not in m.body and "919000000517" not in m.body for m in sender.sent), "counts only: never a number"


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
    assert confirms == [{"did_purchase_ids": [12], "channel_purchase_ids": [8], "renew_for_client": True}], "(N2) one payment: the customer's number WITH its line (number and channel together or neither); was: one for the customer, one for the channels"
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


def test_no_payment_is_started_near_the_end_of_the_job_and_the_team_hears_it() -> None:
    # (L1) price + write down + pay + confirm need time: with less than 45 seconds of the 120-second job left, nothing is started
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    sender = FakeEmailSender()
    job = Renewals(fake.api(), RenewalSettings(mode="renew", month_max_inr=100000.0), Team(rpc, sender, clock()), clock(), rpc, seconds_left=lambda: 30.0)
    job.run("tok")
    assert "/reseller/renew/summary" not in fake.paths() and "/reseller/renew/confirm" not in fake.paths()
    assert "renew_stopped" in rpc.words(), "the team hears that payments were not tried"


def test_the_monthly_limit_refuses_a_customer_s_number_and_line_together() -> None:
    # (N2) at the monthly limit a customer gets neither number nor line, never a number without its line
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, _ = renewals(fake, rpc, "renew", month_max_inr=1.0)
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths() and "renew_month_limit" in rpc.words()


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
    assert [p for p in fake.paths() if p == "/reseller/renew/confirm"] == ["/reseller/renew/confirm"] and "renew_failed" in rpc.words(), "the first unclear answer stops the pass (review 3 A); nothing again within the hour"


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


def test_two_starts_of_the_worker_in_one_hour_make_exactly_one_pass() -> None:
    """The production worker is a job started every minute: each start is a new process with an empty in-memory mark; the database hands each hour's pass to one of them."""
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


# ---------------------------------------------------------------------------------------------------------------- the customer pays first (31 Dec 2026)
def test_alert_mode_asks_the_customer_check_without_taking_any_rent() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, _ = renewals(fake, rpc, "alert")
    job.run("tok")
    assert rpc.gate_asks and "p_take" not in rpc.gate_asks[0], "the check takes no money (no early rent, review round 1)"
    assert rpc.gate_asks[0]["p_dids"] == [{"number": "+919000000517", "expiry": "2026-12-31"}]
    assert "/reseller/renew/confirm" not in fake.paths()


def test_renew_mode_pays_only_what_a_customer_already_paid_for() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.gate = {"+919000000517": False, "ch:8": True}
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert [b for _, p, b in fake.calls if p == "/reseller/renew/confirm"] == [{"did_purchase_ids": [], "channel_purchase_ids": [8], "renew_for_client": True}]
    assert "customer_lapse" in rpc.words(), "a paying customer's number that lapses is red (review round 1)"


def test_nothing_is_paid_when_no_customer_paid() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.gate = {}
    job, sender = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "/reseller/renew/summary" not in fake.paths() and "/reseller/renew/confirm" not in fake.paths()
    assert "renew_unpaid" in rpc.words()
    assert all("0517" not in m.body for m in sender.sent), "counts only: never a number"


def test_a_customer_check_that_cannot_be_asked_pays_nothing_and_is_loud() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.gate_fails = True
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths() and "gate_failed" in rpc.words()
    assert [a["p_severity"] for a in rpc.raised if a["p_kind"] == "gate_failed"] == ["over"]


def test_voicelink_renewing_by_itself_without_a_paying_customer_is_loud() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=True), FakeRpc()
    rpc.gate = {}
    job, _ = renewals(fake, rpc, "alert")
    job.run("tok")
    assert [a["p_severity"] for a in rpc.raised if a["p_kind"] == "auto_renew_unpaid"] == ["over"]


def test_the_one_renewal_at_our_cost_is_recorded_after_the_payment() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.own_cost = {"+919000000517"}
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert [(a["p_own_numbers"], a["p_own_expiries"]) for a in rpc.renewed if a["p_own_numbers"]] == [(["+919000000517"], ["2026-12-31"])]


def test_no_record_of_our_cost_when_the_payment_failed() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False, confirm_fails=True), FakeRpc()
    rpc.own_cost = {"+919000000517"}
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert rpc.renewed == []


# ---------------------------------------------------------------------------------------------------------------- review round 1 (31 Dec 2026)
class TwoCustomers(FakeVoiceLink):
    """Two numbers of two businesses ending on 31 Dec: one payment each."""

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.split("/api/v1")[-1]
        if path == "/reseller/renew/list":
            self.calls.append((request.method, path, {}))
            return httpx.Response(200, json={"status": True, "data": {"dids": [
                {"purchase_id": 12, "auto_renew": False, "did_number": "+919000000517", "old_expiry": "31 Dec 2026", "renewal_cost": 299},
                {"purchase_id": 13, "auto_renew": False, "did_number": "+919000000729", "old_expiry": "31 Dec 2026", "renewal_cost": 299}], "channels": []}})
        if path == "/reseller/renew/summary":
            body = json.loads(request.content)
            self.calls.append((request.method, path, body))
            total = self.summary_total if self.summary_total is not None and 13 in body["did_purchase_ids"] else 299.0
            return httpx.Response(200, json={"status": True, "data": {"total": total, "wallet_balance": self.balance, "did_items": [{"purchase_id": i} for i in body["did_purchase_ids"]], "channel_items": []}})
        return super().handler(request)


def test_one_payment_per_customer_and_one_refusal_never_blocks_the_others() -> None:
    fake, rpc = TwoCustomers(summary_total=5000.0), FakeRpc()
    rpc.tenant_of = {"+919000000517": "t-a", "+919000000729": "t-b"}
    job, _ = renewals(fake, rpc, "renew", max_inr=1000.0)
    job.run("tok")
    confirms = [b["did_purchase_ids"] for _, p, b in fake.calls if p == "/reseller/renew/confirm"]
    assert confirms == [[12]], "the dear one is refused, the other customer is still renewed"
    assert "renew_too_dear" in rpc.words() and [a["p_tenant_id"] for a in rpc.renewed] == ["t-a"]


def test_the_monthly_limit_stops_a_payment_and_is_loud() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.month_paid = 900.0
    job, _ = renewals(fake, rpc, "renew", month_max_inr=1000.0)
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths() and [a["p_severity"] for a in rpc.raised if a["p_kind"] == "renew_month_limit"] == ["over"]


def test_no_monthly_limit_set_means_nothing_is_paid() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, _ = renewals(fake, rpc, "renew", month_max_inr=0.0)
    job.run("tok")
    assert "/reseller/renew/confirm" not in fake.paths()


def test_a_paying_customer_number_about_to_lapse_is_red_and_mailed() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.gate = {"ch:8": True}
    job, sender = renewals(fake, rpc, "alert")
    job.run("tok")
    assert [a["p_severity"] for a in rpc.raised if a["p_kind"] == "customer_lapse"] == ["over"]
    assert any("paying customer" in m.body for m in sender.sent)


def test_the_pass_runs_again_the_next_hour() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, _ = renewals(fake, rpc, "alert")
    job.run("tok")
    reads = len(fake.calls)
    rpc.claimed.discard("renewals")   # the database hands out the next hour's slot
    job._now = clock(DAY.replace(hour=9))
    job.run("tok")
    assert len(fake.calls) > reads, "a new hour reads VoiceLink again (numbers bought or topped up on the last day are caught)"


# ---------------------------------------------------------------------------------------------------------------- review round 2 (31 Dec 2026)
def test_two_passes_never_pay_the_same_item_twice() -> None:
    """10:59 and 11:00 are two clock hours: the ledger row written BEFORE the payment is the guard."""
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    rpc.claimed.discard("renewals")
    job._now = clock(DAY.replace(hour=9))
    job.run("tok")
    assert [p for p in fake.paths() if p == "/reseller/renew/confirm"] == ["/reseller/renew/confirm"], "(N2) the customer's number and its line in one payment, once"


def test_an_unclear_confirm_is_never_paid_again_and_is_red() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False, confirm_fails=True), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "unknown" in set(rpc.items.values()), "the first unclear answer stops the pass: later groups stay unwritten"
    fake.confirm_fails = False
    rpc.claimed.discard("renewals")
    job._now = clock(DAY.replace(hour=9))
    job.run("tok")
    assert [p for p in fake.paths() if p == "/reseller/renew/confirm"].count("/reseller/renew/confirm") == 1, "(N2: number and line in one payment) no new confirm after the unclear one"
    assert [a["p_severity"] for a in rpc.raised if a["p_kind"] == "renewal_unknown"][:1] == ["over"]


def test_a_refused_price_removes_the_rows_so_a_later_pass_may_try_again() -> None:
    fake, rpc = FakeVoiceLink(summary_total=5000.0), FakeRpc()
    job, _ = renewals(fake, rpc, "renew", max_inr=1000.0)
    job.run("tok")
    assert rpc.items == {}


def test_another_pass_still_running_means_no_pass() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.lease = "someone-else"
    job, _ = renewals(fake, rpc, "renew")
    assert job.run("tok") == 0 and fake.calls == []


def test_every_end_is_written_on_every_pass() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=True), FakeRpc()
    job, _ = renewals(fake, rpc, "alert")
    job.run("tok")
    assert rpc.ends and rpc.ends[0]["number"] == "+919000000517"


def test_a_word_is_mailed_once_a_day_not_every_hour() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    job, sender = renewals(fake, rpc, "alert")
    job.run("tok")
    first = len(sender.sent)
    rpc.claimed.discard("renewals")
    later, sender2 = renewals(fake, rpc, "alert")   # a new process the next hour: its own memory is empty
    later._now = clock(DAY.replace(hour=9))
    later.run("tok")
    assert first > 0 and sender2.sent == []


def test_the_last_day_makes_not_yet_red_but_not_before() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.gate = {"ch:8": True}

    def not_yet(token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        return {"dids": [{"number": d["number"], "renew": False, "why": "not_yet", "own_cost": False, "tenant_id": "t-a"} for d in args["p_dids"]], "channels": []}

    rpc.object = lambda token, function, args: not_yet(token, function, args) if function == "scheduler_voicelink_renew_gate" else FakeRpc.object(rpc, token, function, args)  # type: ignore[method-assign]
    job, _ = renewals(fake, rpc, "alert")
    job.run("tok")
    assert "customer_lapse" not in rpc.words(), "two days before the end: the rent may still come"


# ---------------------------------------------------------------------------------------------------------------- review round 3 (31 Dec 2026)
def test_a_clear_refusal_at_confirm_is_not_unknown() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    original = fake.handler

    def refused(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/reseller/renew/confirm"):
            return httpx.Response(422, json={"status": False, "message": "refused"})
        return original(request)

    fake.handler = refused  # type: ignore[method-assign]
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "unknown" not in rpc.items.values() and rpc.items == {}, "nothing was paid: the rows go, a later pass may try again"


def test_a_number_and_a_channel_with_the_same_purchase_id_are_both_kept_apart() -> None:
    class SameId(FakeVoiceLink):
        def handler(self, request: httpx.Request) -> httpx.Response:
            if request.url.path.split("/api/v1")[-1] == "/reseller/renew/list":
                self.calls.append((request.method, "/reseller/renew/list", {}))
                return httpx.Response(200, json={"status": True, "data": {
                    "dids": [{"purchase_id": 7, "auto_renew": False, "did_number": "+919000000517", "old_expiry": "31 Dec 2026", "renewal_cost": 299}],
                    "channels": [{"purchase_id": 7, "auto_renew": False, "old_expiry": "31 Dec 2026", "renewal_cost": 99}]}})
            return super().handler(request)

    fake, rpc = SameId(), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert {(k[0], k[1]) for k in rpc.items} == {(7, "did"), (7, "channel")}


def test_a_higher_count_the_same_day_is_mailed_again() -> None:
    rpc = FakeRpc()
    team = Team(rpc, FakeEmailSender(), clock())
    assert team.tell("tok", "customer_lapse", "VoiceLink renewals", "1 number", count=1)
    team2 = Team(rpc, FakeEmailSender(), clock())
    assert not team2.tell("tok", "customer_lapse", "VoiceLink renewals", "1 number", count=1), "the same count: not again"
    assert team2.tell("tok", "customer_lapse", "VoiceLink renewals", "2 numbers", count=2), "a second lapsing customer: told again"


def test_a_paid_renewal_whose_end_did_not_move_is_red() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    rpc.items[(12, "did", "2026-12-31")] = "paid"
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert [a["p_severity"] for a in rpc.raised if a["p_kind"] == "renewal_not_applied"][:1] == ["over"]


# ---------------------------------------------------------------------------------------------------------------- money check 4 (31 Dec 2026)
def _fail_on(fake: FakeVoiceLink, path: str, response: httpx.Response) -> None:
    original = fake.handler

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(path):
            fake.calls.append((request.method, path, {}))
            return response
        return original(request)

    fake.handler = handler  # type: ignore[method-assign]


def test_a_408_at_confirm_is_unclear_never_a_clear_refusal() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    _fail_on(fake, "/reseller/renew/confirm", httpx.Response(408))
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert "unknown" in rpc.items.values(), "408 may have paid: unknown, never paid again by itself"


def test_a_slow_price_answer_stops_the_pass_and_writes_nothing() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False), FakeRpc()
    _fail_on(fake, "/reseller/renew/summary", httpx.Response(504))
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert rpc.items == {}, "nothing is written down before the price is known"
    assert [p for p in fake.paths() if p == "/reseller/renew/summary"] == ["/reseller/renew/summary"], "the pass stops at the first slow answer"


def test_the_amount_written_down_comes_from_the_price_answer() -> None:
    fake, rpc = FakeVoiceLink(auto_renew=False, summary_total=310.0), FakeRpc()
    job, _ = renewals(fake, rpc, "renew")
    job.run("tok")
    assert round(sum(rpc.amounts.values()), 2) == 310.0, "(N2) one payment of 310 (the price answer) for the number and its line, not the list's renewal_cost"


def test_a_second_customer_lapsing_the_same_day_is_told_again() -> None:
    # (9) the alert remembers which items it told about: a new one is told, the same one is not
    rpc = FakeRpc()
    sender = FakeEmailSender()
    team = Team(rpc, sender, clock())
    assert team.tell("tok", "customer_lapse", "VoiceLink renewals", "One customer's number will lapse.", count=1, keys=["12"])
    assert not team.tell("tok", "customer_lapse", "VoiceLink renewals", "One customer's number will lapse.", count=1, keys=["12"]), "the same customer: not again"
    assert team.tell("tok", "customer_lapse", "VoiceLink renewals", "One customer's number will lapse.", count=1, keys=["31"]), "another customer, same count: told"
    assert rpc.raised[-1].get("p_keys") == ["31"]
