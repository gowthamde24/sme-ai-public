"""The worker's automatic VoiceLink supply (18 Dec 2026): renewals and channels. ALL OFF by default; nothing here runs unless VOICELINK_RENEWALS or VOICELINK_CHANNEL_SUPPLY is set, and money only moves behind two more switches.

VOICELINK_RENEWALS=off|alert|renew (daily)
    alert  reads VoiceLink's renewal list and our wallet and tells the team, in closed words with counts, when an item expires within 10 days without being set to renew by itself (VoiceLink creates numbers and channels
           with auto_renew ON and can switch it off), and when the wallet would not cover what is coming (10 days ahead, again at 3 days, and for the next month after any payment).
    renew  also pays the renewal of what expires within 3 days and is not set to renew (`POST renew/confirm`), only when: a summary prices EXACTLY the purchases asked, the total is within VOICELINK_RENEW_MAX_INR, and the wallet
           keeps VOICELINK_RENEW_WALLET_FLOOR_INR afterwards; at most one pass a day.
VOICELINK_CHANNEL_SUPPLY (daily caps in the database, so a restart never lifts them)
    reads the free channels and the businesses that have waited more than 15 minutes, and, when VOICELINK_CHANNEL_BUY is also on, buys 1 to 3 channels when the free pool is below
    VOICELINK_CHANNEL_MIN_FREE or a business is waiting: VOICELINK_CHANNEL_BUYS_PER_DAY purchases a day (default 1), VOICELINK_CHANNEL_MONTHLY_MAX channels a month, under the buyer's own guards (price cap, summary check, wallet floor).
What stays manual: topping up our VoiceLink wallet is a payment only the owner makes; we only tell the team early.

Every alert is closed words and counts: no number, id, name or amount of money of a customer. The team sees a row in the staff alert list (kind `voicelink_supply`, one per word and day, raised through
public.scheduler_voicelink_alert_raise) and an e-mail to the staff owner accounts. The alert for a business that waits for a channel is not raised here: it is its own (`channel_wait_long`), from the database."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol

from app.billing.mail import Email, EmailSender
from app.config import Settings
from app.rpc_base import RpcClient
from app.telephony import voicelink_renew as vr
from app.telephony.channel_stock import ChannelBuyRefused, ChannelBuySettings, buy_channels
from app.telephony.voicelink_api import VoicelinkApi, VoicelinkError

log = logging.getLogger("app.voicelink_supply")
WAIT_MINUTES = 15
CHANNEL_PASS_MINUTES = 15   # the channel pass runs at most once in this many minutes (19 Dec 2026; the database keeps the slot)

WORDS = {
    "auto_renew_off": "{n} VoiceLink number(s) or channel(s) expire within 10 days and are not set to renew by themselves. Open VoiceLink and renew them, or switch auto-renew on.",
    "expires_soon": "{n} VoiceLink number(s) or channel(s) expire within 3 days.",
    "wallet_short_10d": "The VoiceLink wallet would not cover what expires within 10 days. Add money to the VoiceLink wallet (a payment only the owner makes).",
    "wallet_short_3d": "The VoiceLink wallet would not cover what expires within 3 days. Add money to the VoiceLink wallet now (a payment only the owner makes).",
    "wallet_short_next": "The VoiceLink wallet would not cover another month of everything we hold there. Add money to the VoiceLink wallet (a payment only the owner makes).",
    "read_failed": "VoiceLink's renewal list could not be read today.",
    "renew_unexpected": "A renewal was not paid: VoiceLink's price list did not match what was asked.",
    "renew_too_dear": "A renewal was not paid: it costs more than the limit set for one renewal.",
    "renew_wallet_low": "A renewal was not paid: it would leave the VoiceLink wallet below the floor. Add money to the VoiceLink wallet.",
    "renew_failed": "A renewal was refused or failed at VoiceLink. Check it in VoiceLink.",
    "renewed": "{n} VoiceLink purchase(s) were renewed from our wallet.",
    "channels_bought": "{n} VoiceLink channel(s) were bought for new businesses.",
    "channels_refused": "A channel purchase was stopped ({reason}). Check VoiceLink.",
    "channels_capped": "The channel purchase limit for this month is reached and a business is waiting. Buy a channel in VoiceLink.",
    "channels_day_used": "Today's channel orders are used up and a business is waiting, or no channel is free for the next one. Buy a channel in VoiceLink, or allow more orders a day.",
    "channels_unread": "The number of free VoiceLink channels could not be read.",
}
SEVERE = frozenset({"wallet_short_3d", "renew_wallet_low", "renew_failed", "channels_capped"})   # shown in red; the rest are warnings


class SupplyRpc(Protocol):
    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def call(self, token: str, function: str, args: dict[str, Any]) -> Any: ...


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _who(address: str) -> str:
    return hashlib.sha256(address.lower().encode()).hexdigest()[:8]


class Team:
    """Tells the staff. One message per word per day (in memory, and the database keeps one row per kind and day; the e-mail idempotency key covers a restart on the same day)."""

    def __init__(self, rpc: SupplyRpc, sender: EmailSender, now: Callable[[], datetime] = _utc_now) -> None:
        self._rpc, self._sender, self._now = rpc, sender, now
        self._told: set[str] = set()

    def tell(self, token: str, key: str, subject: str, detail: str, *, mail: bool = True) -> bool:
        kind = key.split(":")[0]
        mark = f"{self._now().date().isoformat()}:{key}"
        if mark in self._told:
            return False
        self._told.add(mark)
        log.info("voicelink_supply told key=%s", kind)
        try:
            self._rpc.call(token, "scheduler_voicelink_alert_raise", {"p_kind": kind, "p_title": subject[:80], "p_detail": detail[:300], "p_severity": "over" if kind in SEVERE else "warn"})
        except Exception as exc:  # noqa: BLE001 - a failed row never stops the job; the e-mail still goes
            log.warning("voicelink_supply alert_row_failed %s", exc.__class__.__name__)
        if mail:
            try:
                emails = [e for e in (self._rpc.object(token, "ops_alert_recipients", {}).get("emails") or []) if isinstance(e, str) and "@" in e]
            except Exception as exc:  # noqa: BLE001 - a failed look-up never stops the job
                log.warning("voicelink_supply recipients_failed %s", exc.__class__.__name__)
                emails = []
            for address in emails:
                self._sender.send(Email(to=address, subject=f"[Stack19] {subject}"[:200], body=detail + "\n\nOpen the staff console, Alerts.", idempotency_key=f"vl-supply-{mark}-{_who(address)}"[:120]))
        return True


def _say(word: str, **fields: Any) -> str:
    return WORDS[word].format(**fields)


# ---------------------------------------------------------------------------------------------------------------- renewals
@dataclass(frozen=True)
class RenewalSettings:
    mode: str = "off"                 # off | alert | renew
    max_inr: float = 1000.0
    wallet_floor_inr: float = 500.0


class Renewals:
    def __init__(self, api: VoicelinkApi, settings: RenewalSettings, team: Team, now: Callable[[], datetime] = _utc_now, rpc: SupplyRpc | None = None) -> None:
        self._api, self._s, self._team, self._now, self._rpc = api, settings, team, now, rpc
        self._done: date | None = None

    def run(self, token: str) -> int:
        if self._s.mode == "off":
            return 0
        today = self._now().date()
        if self._done == today:
            return 0   # one pass a day; a second call changes nothing
        self._done = today
        if self._rpc is not None and not self._claimed_today(token):
            return 0   # another start of the worker already did today's pass (the worker is a job started every minute, so the mark above is lost between starts)
        try:
            wallet = self._api.wallet().balance
            items = vr.renewable_items(self._api)
        except VoicelinkError as exc:
            log.warning("voicelink_renewals read_failed reason=%s", exc.reason)
            return int(self._team.tell(token, "read_failed", "VoiceLink renewals", _say("read_failed")))
        told = 0
        for finding in vr.evaluate(items, wallet, today, self._s.wallet_floor_inr):
            told += int(self._team.tell(token, finding.word, "VoiceLink renewals", _say(finding.word, n=finding.count)))
        if self._s.mode == "renew":
            told += self._renew(token, items, today)
        return told

    def _claimed_today(self, token: str) -> bool:
        """The database hands today's pass to exactly one start; a database that cannot be asked means no pass (never a read of VoiceLink every minute)."""
        rpc = self._rpc
        if rpc is None:
            return True
        try:
            return rpc.call(token, "scheduler_voicelink_pass_claim", {"p_kind": "renewals"}) is True
        except Exception as exc:  # noqa: BLE001 - fail closed: no claim, no pass
            log.warning("voicelink_renewals claim_failed %s", exc.__class__.__name__)
            return False

    def _renew(self, token: str, items: list[vr.Renewable], today: date) -> int:
        horizon = today + timedelta(days=vr.FALLBACK_DAYS)
        due = [i for i in items if i.auto_renew is False and i.expiry is not None and i.expiry <= horizon]
        if not due:
            return 0
        dids = sorted(i.purchase_id for i in due if i.kind == "did")
        channels = sorted(i.purchase_id for i in due if i.kind == "channel")
        try:
            summary = vr.renew_summary(self._api, dids, channels)
        except VoicelinkError:
            return int(self._team.tell(token, "renew_failed", "VoiceLink renewal", _say("renew_failed")))
        if summary.did_ids != frozenset(dids) or summary.channel_ids != frozenset(channels):
            return int(self._team.tell(token, "renew_unexpected", "VoiceLink renewal", _say("renew_unexpected")))   # nothing is confirmed
        if summary.total_inr > self._s.max_inr:
            return int(self._team.tell(token, "renew_too_dear", "VoiceLink renewal", _say("renew_too_dear")))
        if summary.wallet_inr - summary.total_inr < self._s.wallet_floor_inr:
            return int(self._team.tell(token, "renew_wallet_low", "VoiceLink renewal", _say("renew_wallet_low")))
        try:
            vr.renew_confirm(self._api, dids, channels, renew_for_client=True)   # THE PAYMENT: exactly the purchases that were priced
        except VoicelinkError as exc:
            log.warning("voicelink_renewals confirm_failed reason=%s", exc.reason)
            return int(self._team.tell(token, "renew_failed", "VoiceLink renewal", _say("renew_failed")))
        told = int(self._team.tell(token, "renewed", "VoiceLink renewal", _say("renewed", n=len(dids) + len(channels))))
        told += self._after_payment(token, [i for i in items if i not in due], today)
        return told

    def _after_payment(self, token: str, rest: list[vr.Renewable], today: date) -> int:
        """After a payment: would the wallet still cover another month of everything we hold there?"""
        try:
            wallet = self._api.wallet().balance
        except VoicelinkError:
            return 0
        return sum(int(self._team.tell(token, f.word, "VoiceLink wallet", _say(f.word, n=f.count))) for f in vr.evaluate(rest, wallet, today, self._s.wallet_floor_inr) if f.word == "wallet_short_next")


# ---------------------------------------------------------------------------------------------------------------- channels
@dataclass(frozen=True)
class ChannelSupplySettings:
    buy: ChannelBuySettings
    min_free: int = 2
    monthly_max: int = 3
    buys_per_day: int = 1


class ChannelSupply:
    def __init__(self, api: VoicelinkApi, rpc: SupplyRpc, settings: ChannelSupplySettings, team: Team, now: Callable[[], datetime] = _utc_now) -> None:
        self._api, self._rpc, self._s, self._team, self._now = api, rpc, settings, team, now

    def run(self, token: str) -> int:
        if not self._slot_claimed(token):
            return 0   # another start of the worker already ran this 15-minute slot (the worker is a job started every minute)
        waiting = self._rpc.object(token, "scheduler_line_waits_long", {"p_minutes": WAIT_MINUTES})
        long_ids = [str(i) for i in waiting.get("long") or []]
        try:
            free = self._api.free_channels()
        except VoicelinkError:
            free = None
        told = 0
        low = free is not None and free < self._s.min_free
        if not (low or long_ids) or not self._s.buy.enabled:
            return told
        stats = self._rpc.object(token, "scheduler_channel_buy_stats", {})
        if int(stats.get("today") or 0) >= self._s.buys_per_day:
            # the day's purchases are made (counted in the database, so a restart never lifts it). A business waits, or no channel is left (the next press for a line is refused): the team
            # hears it as the month's limit does (the same alert kind)
            if long_ids or free == 0:
                told += int(self._team.tell(token, "channels_capped:day", "VoiceLink channels", _say("channels_day_used")))
            return told
        room = self._s.monthly_max - int(stats.get("month_channels") or 0)
        if room <= 0:
            return told + int(self._team.tell(token, "channels_capped", "VoiceLink channels", _say("channels_capped")))
        want = max(1, min(3, room, (self._s.min_free - free) if free is not None and free < self._s.min_free else 1))
        try:
            bought = buy_channels(self._api, self._s.buy, want, or_fewer=True)   # THE PURCHASE, under the buyer's own guards; as many as the price cap of one order allows
        except ChannelBuyRefused as refused:
            return told + int(self._team.tell(token, f"channels_refused:{refused.reason}", "VoiceLink channels", _say("channels_refused", reason=refused.reason)))
        self._rpc.call(token, "scheduler_channel_buy_note", {"p_channels": bought.count})
        told += int(self._team.tell(token, "channels_bought", "VoiceLink channels", _say("channels_bought", n=bought.count)))
        return told + self._after_purchase(token)

    def _slot_claimed(self, token: str) -> bool:
        """The database hands each 15-minute slot to exactly one start; a database that cannot be asked means no pass (never a VoiceLink read every minute)."""
        try:
            return self._rpc.call(token, "scheduler_voicelink_slot_claim", {"p_kind": "channels", "p_minutes": CHANNEL_PASS_MINUTES}) is True
        except Exception as exc:  # noqa: BLE001 - fail closed: no claim, no pass
            log.warning("voicelink_channels claim_failed %s", exc.__class__.__name__)
            return False

    def _after_purchase(self, token: str) -> int:
        """After a purchase: would the wallet still cover another month of everything we hold at VoiceLink?"""
        try:
            wallet = self._api.wallet().balance
            items = vr.renewable_items(self._api)
        except VoicelinkError:
            return 0
        return sum(int(self._team.tell(token, f.word, "VoiceLink wallet", _say(f.word, n=f.count))) for f in vr.evaluate(items, wallet, self._now().date(), self._s.buy.wallet_floor_inr) if f.word == "wallet_short_next")


# ---------------------------------------------------------------------------------------------------------------- the worker's pass
def build_voicelink_supply(settings: Settings, rest_url: str, anon_key: str, sender: EmailSender, *, api: VoicelinkApi | None = None, rpc: SupplyRpc | None = None, now: Callable[[], datetime] = _utc_now) -> Callable[[str], int] | None:
    """None while both switches are off (the default) or the VoiceLink login is missing. Otherwise a function taking the scheduler token and returning how many alerts were raised in this run."""
    mode = settings.voicelink_renewals
    supply = bool(settings.voicelink_channel_supply)
    if mode == "off" and not supply:
        return None
    if api is None:
        user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
        password = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
        if not (user and password):
            log.warning("voicelink supply off: the VoiceLink login is missing")
            return None
        api = VoicelinkApi(user, password, base_url=settings.voicelink_api_base)
    client: SupplyRpc = rpc if rpc is not None else RpcClient(rest_url, anon_key)
    team = Team(client, sender, now)
    renewals = Renewals(api, RenewalSettings(mode=mode, max_inr=float(settings.voicelink_renew_max_inr), wallet_floor_inr=float(settings.voicelink_renew_wallet_floor_inr)), team, now, client) if mode != "off" else None
    channels = ChannelSupply(api, client, ChannelSupplySettings(
        buy=ChannelBuySettings(enabled=bool(settings.voicelink_channel_buy), max_total_inr=float(settings.voicelink_channel_buy_max_inr), wallet_floor_inr=float(settings.voicelink_channel_wallet_floor_inr)),
        min_free=int(settings.voicelink_channel_min_free), monthly_max=int(settings.voicelink_channel_monthly_max), buys_per_day=int(settings.voicelink_channel_buys_per_day)), team, now) if supply else None

    def run(token: str) -> int:
        done = 0
        if renewals is not None:
            done += renewals.run(token)
        if channels is not None:
            done += channels.run(token)
        return done

    return run


__all__ = ["ChannelSupply", "ChannelSupplySettings", "RenewalSettings", "Renewals", "Team", "WORDS", "build_voicelink_supply"]
