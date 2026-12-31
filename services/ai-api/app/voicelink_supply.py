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
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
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
    "auto_renew_off": "{n} VoiceLink number(s) or channel(s) expire within 10 days and do not renew by themselves (as it should be): the customer check decides which we renew.",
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
    "renew_unpaid": "{n} VoiceLink number(s) or channel(s) ending within 3 days have no customer who paid the next month (stopped, held, rent off, no business). They are not renewed and will lapse.",
    "auto_renew_unpaid": "{n} VoiceLink number(s) or channel(s) are set to renew by themselves at VoiceLink, but no customer paid the next month. Switch auto-renew off for them in VoiceLink, or we pay without a customer.",
    "gate_failed": "The customer check before renewals could not be asked: nothing was renewed. It is tried again next hour.",
    "customer_lapse": "{n} paying customer number(s) end at VoiceLink within 3 days and will NOT be renewed (rent unpaid, not due yet, rent off or released). Look at them now.",
    "list_empty": "VoiceLink's renewal list came back empty although we hold numbers and channels there. Check VoiceLink.",
    "expiry_unread": "{n} VoiceLink item(s) came without a readable end date: they cannot be checked or renewed. Check VoiceLink.",
    "auto_renew_unknown": "{n} VoiceLink item(s) do not say whether they renew by themselves: we treat them as not. Check them in VoiceLink and switch auto-renew off.",
    "renew_month_limit": "A renewal was not paid: it would go above this month's renewal limit (or the month could not be read). Raise the limit only with the owner's yes.",
    "renew_record_failed": "A renewal was paid at VoiceLink but could not be written down: the monthly limit and the own-cost rule do not know it. Write it down by hand.",
    "renewal_unknown": "{n} VoiceLink renewal(s) have an unclear result (a pass stopped or VoiceLink did not answer after the payment was sent). They are never paid again by themselves: check them in VoiceLink.",
    "setting_up_long": "{n} number(s) bought for a business are still being set up after one renewal: they are not renewed again by themselves. Look at them.",
    "renew_stopped": "The renewal pass stopped after an unclear or slow answer from VoiceLink: {n} paying customer(s) were not tried. Check VoiceLink; the next pass tries again.",
    "renewal_not_applied": "{n} VoiceLink renewal(s) were paid but VoiceLink still shows the old end date: the customer paid and could lose the number. Check them in VoiceLink now.",
    "channels_bought": "{n} VoiceLink channel(s) were bought for new businesses.",
    "channels_refused": "A channel purchase was stopped ({reason}). Check VoiceLink.",
    "channels_capped": "The channel purchase limit for this month is reached and a business is waiting. Buy a channel in VoiceLink.",
    "channels_day_used": "Today's channel orders are used up and a business is waiting, or no channel is free for the next one. Buy a channel in VoiceLink, or allow more orders a day.",
    "channels_unread": "The number of free VoiceLink channels could not be read.",
}
SEVERE = frozenset({"renew_stopped", "renewal_not_applied", "renewal_unknown", "setting_up_long", "wallet_short_3d", "renew_wallet_low", "renew_failed", "channels_capped", "auto_renew_unpaid", "gate_failed", "customer_lapse", "list_empty", "expiry_unread",
                    "auto_renew_unknown", "renew_month_limit", "renew_too_dear", "renew_unexpected", "renew_record_failed"})   # shown in red; the rest are warnings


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

    def tell(self, token: str, key: str, subject: str, detail: str, *, mail: bool = True, count: int | None = None, keys: list[str] | None = None) -> bool:
        kind = key.split(":")[0]
        mark = f"{self._now().date().isoformat()}:{key}:{count}:{','.join(sorted(keys or []))}"
        if mark in self._told:
            return False
        self._told.add(mark)
        log.info("voicelink_supply told key=%s", kind)
        new_today = True
        try:
            args: dict[str, Any] = {"p_kind": kind, "p_title": subject[:80], "p_detail": detail[:300], "p_severity": "over" if kind in SEVERE else "warn"}
            if count is not None:
                args["p_count"] = count   # (review 3) a higher count the same day is told again
            if keys:
                args["p_keys"] = sorted(keys)[:500]   # (9) an item not told about today (a second customer the same day) is told again
            new_today = self._rpc.call(token, "scheduler_voicelink_alert_raise", args) is not False
        except Exception as exc:  # noqa: BLE001 - a failed row never stops the job; the e-mail still goes
            log.warning("voicelink_supply alert_row_failed %s", exc.__class__.__name__)
        if not new_today:
            return False   # (review round 2) the database already has today's alert of this kind: the hourly passes never mail it again
        if mail:
            try:
                emails = [e for e in (self._rpc.object(token, "ops_alert_recipients", {}).get("emails") or []) if isinstance(e, str) and "@" in e]
            except Exception as exc:  # noqa: BLE001 - a failed look-up never stops the job
                log.warning("voicelink_supply recipients_failed %s", exc.__class__.__name__)
                emails = []
            sent_any = False
            for address in emails:
                sent_any = bool(self._sender.send(Email(to=address, subject=f"[Stack19] {subject}"[:200], body=detail + "\n\nOpen the staff console, Alerts.", idempotency_key=f"vl-supply-{hashlib.sha256(mark.encode()).hexdigest()[:32]}-{_who(address)}"[:120]))) or sent_any
            if sent_any:
                try:
                    self._rpc.call(token, "scheduler_voicelink_alert_mailed", {"p_kind": kind})   # (review 3) not mailed: tried again on the next pass
                except Exception as exc:  # noqa: BLE001 - at worst one mail more the next pass
                    log.warning("voicelink_supply mailed_mark_failed %s", exc.__class__.__name__)
        return True


def _say(word: str, **fields: Any) -> str:
    return WORDS[word].format(**fields)


# ---------------------------------------------------------------------------------------------------------------- renewals
RENEW_SLOT_MINUTES = 60   # the renewal pass runs at most once an hour (a failed hour is tried again the next); review round 1, 31 Dec 2026
CUSTOMER_LAPSE = frozenset({"not_paid", "not_yet", "rent_off", "released"})   # a customer's number that will lapse: red, and a mail to the team (not_yet only on its last day)
CHANNELS_PER_PAYMENT = 10   # (review round 2) channels go in groups of at most 10, so one big payment never blocks them all
LEASE_MINUTES = 10


JOB_SECONDS = 120.0   # the worker job's task timeout (deploy/cloudrun.sh --task-timeout 120s)
MIN_SECONDS_FOR_A_PAYMENT = 45.0   # (L1) price + write down + pay + confirm fit in this; with less left no payment is started
_JOB_START = time.monotonic()   # the worker process starts with the job: its imports run first


def _job_seconds_left() -> float:
    return JOB_SECONDS - (time.monotonic() - _JOB_START)


@dataclass(frozen=True)
class RenewalSettings:
    mode: str = "off"                 # off | alert | renew
    max_inr: float = 1000.0           # the most ONE payment (one customer's items, or the channels) may cost
    wallet_floor_inr: float = 500.0
    month_max_inr: float = 0.0        # the most all renewal payments of one month (India) may cost; 0 = none is paid


@dataclass
class _Group:
    tenant: str | None
    dids: list[vr.Renewable]
    channels: list[vr.Renewable]
    own_cost: bool = False


class Renewals:
    def __init__(self, api: VoicelinkApi, settings: RenewalSettings, team: Team, now: Callable[[], datetime] = _utc_now, rpc: SupplyRpc | None = None,
                 seconds_left: Callable[[], float] | None = None) -> None:
        self._api, self._s, self._team, self._now, self._rpc = api, settings, team, now, rpc
        self._seconds_left = seconds_left or _job_seconds_left
        self._done: datetime | None = None

    def run(self, token: str) -> int:
        if self._s.mode == "off":
            return 0
        now = self._now()
        hour = now.replace(minute=0, second=0, microsecond=0)
        if self._done == hour:
            return 0   # one pass an hour; a second call changes nothing
        self._done = hour
        if self._rpc is not None and not self._claimed(token):
            return 0   # another start of the worker already did this hour's pass
        lease = uuid.uuid4()
        if self._rpc is not None and not self._leased(token, lease):
            return 0   # (review round 2) another pass still runs (a slot is a clock hour; the lease is the whole pass)
        try:
            return self._pass(token, now)
        finally:
            self._lease_end(token, lease)

    def _pass(self, token: str, now: datetime) -> int:
        today = now.date()
        try:
            wallet = self._api.wallet().balance
            items = vr.renewable_items(self._api)
        except VoicelinkError as exc:
            log.warning("voicelink_renewals read_failed reason=%s", exc.reason)
            return int(self._team.tell(token, "read_failed", "VoiceLink renewals", _say("read_failed")))
        told = 0
        if not items:
            told += int(self._team.tell(token, "list_empty", "VoiceLink renewals", _say("list_empty")))
        unread = [i for i in items if i.expiry is None]
        if unread:
            told += int(self._team.tell(token, "expiry_unread", "VoiceLink renewals", _say("expiry_unread", n=len(unread))))
        unknown = [i for i in items if i.auto_renew is None]
        if unknown:
            told += int(self._team.tell(token, "auto_renew_unknown", "VoiceLink renewals", _say("auto_renew_unknown", n=len(unknown))))
        items = [replace(i, auto_renew=False) if i.auto_renew is None else i for i in items]   # missing = "not by itself": the customer check decides
        self._ends(token, items)
        for finding in vr.evaluate(items, wallet, today, self._s.wallet_floor_inr):
            told += int(self._team.tell(token, finding.word, "VoiceLink renewals", _say(finding.word, n=finding.count)))
        horizon = today + timedelta(days=vr.FALLBACK_DAYS)
        near = [i for i in items if i.expiry is not None and i.expiry <= horizon]
        if not near:
            return told
        answer = self._gate(token, near)
        if answer is None:
            return told + int(self._team.tell(token, "gate_failed", "VoiceLink renewals", _say("gate_failed")))
        allowed, own_cost, tenant_of, why_of, unpaid_from = answer
        unpaid = [i for i in near if (i.kind, i.purchase_id) not in allowed]
        lapsing = [i for i in unpaid if i.kind == "did" and tenant_of.get(i.purchase_id) and why_of.get(i.purchase_id) in CUSTOMER_LAPSE
                   and (why_of.get(i.purchase_id) != "not_yet" or i.expiry == today)]   # not_yet: the rent may still come; red only on the last day
        long = [i for i in unpaid if i.kind == "did" and why_of.get(i.purchase_id) == "setting_up_long"]
        if long:
            told += int(self._team.tell(token, "setting_up_long", "VoiceLink renewals", _say("setting_up_long", n=len(long)), count=len(long)))
        if lapsing:
            told += int(self._team.tell(token, "customer_lapse", "VoiceLink renewals", _say("customer_lapse", n=len(lapsing)), count=len(lapsing),
                                        keys=[str(i.purchase_id) for i in lapsing]))
        if any(i.auto_renew is True for i in unpaid):
            told += int(self._team.tell(token, "auto_renew_unpaid", "VoiceLink renewals", _say("auto_renew_unpaid", n=sum(1 for i in unpaid if i.auto_renew is True))))
        rest = [i for i in unpaid if i not in lapsing and i.auto_renew is False]
        if rest:
            told += int(self._team.tell(token, "renew_unpaid", "VoiceLink renewals", _say("renew_unpaid", n=len(rest))))   # (L5) a mail too: someone must pay or let it go
        if self._s.mode == "renew":
            told += self._renew(token, [i for i in near if (i.kind, i.purchase_id) in allowed and i.auto_renew is False], own_cost, tenant_of, why_of, unpaid_from, items, today)
        return told

    def _claimed(self, token: str) -> bool:
        """The database hands each hour's pass to exactly one start; a database that cannot be asked means no pass."""
        rpc = self._rpc
        if rpc is None:
            return True
        try:
            return rpc.call(token, "scheduler_voicelink_slot_claim", {"p_kind": "renewals", "p_minutes": RENEW_SLOT_MINUTES}) is True
        except Exception as exc:  # noqa: BLE001 - fail closed: no claim, no pass
            log.warning("voicelink_renewals claim_failed %s", exc.__class__.__name__)
            return False

    def _leased(self, token: str, lease: uuid.UUID) -> bool:
        rpc = self._rpc
        if rpc is None:
            return True
        try:
            return rpc.call(token, "scheduler_voicelink_lease", {"p_token": str(lease), "p_minutes": LEASE_MINUTES}) is True
        except Exception as exc:  # noqa: BLE001 - fail closed: no lease, no pass
            log.warning("voicelink_renewals lease_failed %s", exc.__class__.__name__)
            return False

    def _lease_end(self, token: str, lease: uuid.UUID) -> None:
        if self._rpc is None:
            return
        try:
            self._rpc.call(token, "scheduler_voicelink_lease_end", {"p_token": str(lease)})
        except Exception as exc:  # noqa: BLE001 - the lease runs out by itself
            log.warning("voicelink_renewals lease_end_failed %s", exc.__class__.__name__)

    def _ends(self, token: str, items: list[vr.Renewable]) -> None:
        """(review round 2) the end of EVERY number we hold, every pass: Renew now never refuses a living number."""
        if self._rpc is None:
            return
        rows = [{"number": i.number, "expiry": i.expiry.isoformat()} for i in items if i.kind == "did" and i.number and i.expiry is not None]
        if not rows:
            return
        try:
            self._rpc.call(token, "scheduler_voicelink_expiries_set", {"p_items": rows})
        except Exception as exc:  # noqa: BLE001 - the next pass writes them again
            log.warning("voicelink_renewals ends_failed %s", exc.__class__.__name__)

    def _gate(self, token: str, near: list[vr.Renewable]) -> tuple[set[tuple[str, int]], set[tuple[str, int]], dict[int, str], dict[int, str], dict[int, str]] | None:
        """The database says which items have a customer whose month reaches the VoiceLink end (or are ours), and for whom. No database, no answer: nothing is paid."""
        if self._rpc is None:
            return None
        dids = [i for i in near if i.kind == "did" and i.number and i.expiry is not None]
        try:
            answer = self._rpc.object(token, "scheduler_voicelink_renew_gate", {
                "p_dids": [{"number": i.number, "expiry": i.expiry.isoformat()} for i in dids if i.expiry is not None],
                "p_channels": [{"purchase_id": i.purchase_id, "expiry": i.expiry.isoformat()} for i in near if i.kind == "channel" and i.expiry is not None],
            })
        except Exception as exc:  # noqa: BLE001 - fail closed: no answer, no renewal
            log.warning("voicelink_renewals gate_failed %s", exc.__class__.__name__)
            return None
        by_number = {i.number: i.purchase_id for i in dids}
        ok: set[tuple[str, int]] = set()   # (kind, purchase id): a number and a channel may share a purchase id (review 3 D)
        own: set[tuple[str, int]] = set()
        tenant_of: dict[int, str] = {}
        why_of: dict[int, str] = {}
        unpaid_from: dict[int, str] = {}
        for row in answer.get("dids") or []:
            pid = by_number.get(str(row.get("number") or ""))
            if pid is None:
                continue
            why_of[pid] = str(row.get("why") or "")
            if row.get("unpaid_from"):
                unpaid_from[pid] = str(row["unpaid_from"])
            if row.get("tenant_id"):
                tenant_of[pid] = str(row["tenant_id"])
            if row.get("renew") is True:
                ok.add(("did", pid))
                if row.get("own_cost") is True:
                    own.add(("did", pid))
        for row in answer.get("channels") or []:
            if row.get("renew") is True and isinstance(row.get("purchase_id"), int):
                ok.add(("channel", int(row["purchase_id"])))
        return ok, own, tenant_of, why_of, unpaid_from

    def _renew(self, token: str, due: list[vr.Renewable], own_cost: set[tuple[str, int]], tenant_of: dict[int, str], why_of: dict[int, str], unpaid_from: dict[int, str],
               items: list[vr.Renewable], today: date) -> int:
        """Pays VoiceLink: ONE payment per customer for their paying numbers, then the channels in groups of at most 10, then the own-cost numbers (last, so
        paying customers come first under the limits). One refusal never stops the others. Before each payment its items are written down (the unique key:
        never paid twice); a refused price removes them again; an unclear confirm leaves them 'unknown' (never paid again by itself)."""
        if not due:
            return 0
        paying: dict[str | None, _Group] = {}
        own: dict[str | None, _Group] = {}
        for i in due:
            if i.kind != "did":
                continue
            t = tenant_of.get(i.purchase_id)
            mine_own = ("did", i.purchase_id) in own_cost
            book = own if mine_own else paying
            book.setdefault(t, _Group(tenant=t, dids=[], channels=[], own_cost=mine_own)).dids.append(i)
        chans = [i for i in due if i.kind == "channel"]
        for g in paying.values():   # (N2) each paying customer's line goes WITH their numbers: number and channel together or neither (a monthly limit never leaves a customer with a number but no line)
            take = min(len(g.dids), len(chans))
            g.channels, chans = chans[:take], chans[take:]
        groups = list(paying.values()) + [_Group(tenant=None, dids=[], channels=chans[k : k + CHANNELS_PER_PAYMENT]) for k in range(0, len(chans), CHANNELS_PER_PAYMENT)] + list(own.values())
        told = 0
        paid_any = False

        def stopped(rest: list[_Group]) -> int:   # nothing more is paid in this pass; the team hears how many payments were not tried (customers, or the channels left)
            n = len({x.tenant for x in rest if x.tenant}) + sum(1 for x in rest if not x.tenant)
            return int(self._team.tell(token, "renew_stopped", "VoiceLink renewal", _say("renew_stopped", n=n), count=n)) if n else 0

        for k, g in enumerate(groups):
            if self._seconds_left() < MIN_SECONDS_FOR_A_PAYMENT:   # (L1) no payment is started that the job's end could cut in half
                told += stopped(groups[k:])
                break
            told_g, paid, stop, word = self._pay(token, g, own_cost, why_of, unpaid_from)
            told += told_g
            paid_any = paid_any or paid
            if stop:   # an unclear or slow answer
                told += stopped(groups[k + 1 :])
                break
            if not paid and word == "renew_unexpected" and not g.dids and len(g.channels) > 1:
                ones = [_Group(tenant=None, dids=[], channels=[one]) for one in g.channels]   # (review 3 E) one channel VoiceLink will not price must not block the others
                for j, one_g in enumerate(ones):
                    if self._seconds_left() < MIN_SECONDS_FOR_A_PAYMENT:
                        told += stopped(ones[j:] + groups[k + 1 :])
                        return told + (self._after_payment(token, items, today) if paid_any else 0)
                    told_1, paid_1, stop_1, _ = self._pay(token, one_g, own_cost, why_of, unpaid_from)
                    told += told_1
                    paid_any = paid_any or paid_1
                    if stop_1:   # (L5) the team hears it here too
                        told += stopped(ones[j + 1 :] + groups[k + 1 :])
                        return told + (self._after_payment(token, items, today) if paid_any else 0)
        if paid_any:
            told += self._after_payment(token, items, today)
        return told

    def _pay(self, token: str, g: _Group, own_cost: set[tuple[str, int]], why_of: dict[int, str], unpaid_from: dict[int, str]) -> tuple[int, bool, bool, str | None]:
        """One payment, in this order (money check 4): which items already have a row (never paid again by themselves) -> VoiceLink's price -> the limits ->
        the rows written down with VoiceLink's amounts -> the confirm -> the record. Returns (told, paid, stop: an unclear or slow answer, the refusal word)."""
        rpc = self._rpc
        if rpc is None:
            return 0, False, False, None
        everything = g.dids + g.channels
        told = 0
        ask = [{"purchase_id": i.purchase_id, "kind": i.kind, "expiry": i.expiry.isoformat() if i.expiry else None} for i in everything]
        try:
            known = {"rows": rpc.call(token, "scheduler_voicelink_renewal_known", {"p_items": ask})}
        except Exception as exc:  # noqa: BLE001 - fail closed: nothing is paid
            log.warning("voicelink_renewals known_failed %s", exc.__class__.__name__)
            return int(self._team.tell(token, "renew_failed", "VoiceLink renewal", _say("renew_failed"))), False, False, "renew_failed"
        rows = [x for x in known.get("rows") or [] if isinstance(x, dict)]
        seen = {(str(x.get("kind")), int(x.get("purchase_id") or 0)): str(x.get("state")) for x in rows}
        not_applied = sum(1 for v in seen.values() if v == "paid")
        if not_applied:   # (review 3 B) paid, but VoiceLink still shows the end we paid for
            told += int(self._team.tell(token, "renewal_not_applied", "VoiceLink renewal", _say("renewal_not_applied", n=not_applied), count=not_applied))
        unclear = sum(1 for v in seen.values() if v in ("unknown", "pending"))
        if unclear:
            told += int(self._team.tell(token, "renewal_unknown", "VoiceLink renewal", _say("renewal_unknown", n=unclear), count=unclear))
        mine = [i for i in everything if (i.kind, i.purchase_id) not in seen]
        if not mine:
            return told, False, False, None
        dids = sorted(i.purchase_id for i in mine if i.kind == "did")
        channels = sorted(i.purchase_id for i in mine if i.kind == "channel")
        ids = [i.purchase_id for i in mine]
        kinds = [i.kind for i in mine]
        ends = [i.expiry.isoformat() if i.expiry else None for i in mine]
        keys = {"p_purchase_ids": ids, "p_kinds": kinds, "p_expiries": ends}
        written = False

        def refuse(word: str, *, stop: bool = False) -> tuple[int, bool, bool, str | None]:
            if written:
                try:
                    rpc.call(token, "scheduler_voicelink_renewal_cancel", keys)
                except Exception as exc:  # noqa: BLE001 - the rows stay pending: counted as unclear, never paid by themselves; the team is told
                    log.warning("voicelink_renewals cancel_failed %s", exc.__class__.__name__)
            return told + int(self._team.tell(token, word, "VoiceLink renewal", _say(word))), False, stop, word

        try:
            month = float(rpc.call(token, "scheduler_voicelink_renewal_month", {}) or 0)   # paid + written down (pending / unknown)
        except Exception as exc:  # noqa: BLE001 - fail closed: the month cannot be read, nothing is paid
            log.warning("voicelink_renewals month_failed %s", exc.__class__.__name__)
            return refuse("renew_month_limit")
        try:
            summary = vr.renew_summary(self._api, dids, channels)
        except VoicelinkError as exc:
            slow = exc.reason in ("unreachable", "server", "timeout") or exc.status is None
            return refuse("renew_failed", stop=slow)   # (money check 4) a slow VoiceLink stops the pass: nothing written, nothing paid
        if summary.did_ids != frozenset(dids) or summary.channel_ids != frozenset(channels):
            return refuse("renew_unexpected")   # nothing is confirmed
        if summary.total_inr > self._s.max_inr:
            return refuse("renew_too_dear")
        if month + summary.total_inr > self._s.month_max_inr:
            return refuse("renew_month_limit")
        if summary.wallet_inr - summary.total_inr < self._s.wallet_floor_inr:
            return refuse("renew_wallet_low")
        share = round(summary.total_inr / len(mine), 2)   # (money check 4) the amount from VoiceLink's price answer, never from the list
        amounts = [share] * (len(mine) - 1) + [round(summary.total_inr - share * (len(mine) - 1), 2)]
        try:
            begun = rpc.object(token, "scheduler_voicelink_renewal_begin", {"p_items": [
                {"purchase_id": i.purchase_id, "expiry": i.expiry.isoformat() if i.expiry else None, "kind": i.kind, "number": i.number if i.kind == "did" else "",
                 "tenant_id": g.tenant or "", "why": why_of.get(i.purchase_id, "paid") if i.kind == "did" else "paid", "amount_inr": a,
                 "unpaid_from": unpaid_from.get(i.purchase_id, "") if i.kind == "did" and ("did", i.purchase_id) in own_cost else ""} for i, a in zip(mine, amounts, strict=True)]})
        except Exception as exc:  # noqa: BLE001 - fail closed: nothing paid
            log.warning("voicelink_renewals begin_failed %s", exc.__class__.__name__)
            return refuse("renew_failed")
        written = True
        may = {(str(x["kind"]), int(x["purchase_id"])) for x in begun.get("pay") or [] if isinstance(x, dict) and isinstance(x.get("purchase_id"), int)}
        if may != {(i.kind, i.purchase_id) for i in mine}:
            return refuse("renew_unexpected")   # another pass wrote one of them meanwhile: pay nothing now
        try:
            vr.renew_confirm(self._api, dids, channels, renew_for_client=True)   # THE PAYMENT: exactly the purchases that were priced and written down
        except VoicelinkError as exc:
            log.warning("voicelink_renewals confirm_failed reason=%s", exc.reason)
            if exc.status in (400, 403, 404, 422) or (exc.reason == "refused" and exc.status == 200):
                return refuse("renew_failed")   # (money check 4) only these are clear refusals: nothing was paid, the rows go
            try:
                rpc.call(token, "scheduler_voicelink_renewal_unknown", keys)
            except Exception as exc2:  # noqa: BLE001 - still pending: counted as unclear all the same
                log.warning("voicelink_renewals unknown_failed %s", exc2.__class__.__name__)
            told += int(self._team.tell(token, "renewal_unknown", "VoiceLink renewal", _say("renewal_unknown", n=unclear + len(ids)), count=unclear + len(ids)))
            return told + int(self._team.tell(token, "renew_failed", "VoiceLink renewal", _say("renew_failed"))), False, True, "renew_failed"
        told += int(self._team.tell(token, "renewed", "VoiceLink renewal", _say("renewed", n=len(ids))))
        own = [i for i in mine if i.kind == "did" and ("did", i.purchase_id) in own_cost and i.number and i.expiry is not None]
        try:
            rpc.object(token, "scheduler_voicelink_renewal_paid", {
                "p_tenant_id": g.tenant, "p_total_inr": summary.total_inr, **keys,
                "p_own_numbers": [i.number for i in own], "p_own_unpaid_from": [unpaid_from.get(i.purchase_id) for i in own],
                "p_own_expiries": [i.expiry.isoformat() for i in own if i.expiry is not None]})
        except Exception as exc:  # noqa: BLE001 - the payment is done; the rows stay pending (never paid again by themselves); the team is told
            log.warning("voicelink_renewals record_failed %s", exc.__class__.__name__)
            told += int(self._team.tell(token, "renew_record_failed", "VoiceLink renewal", _say("renew_record_failed")))
        new_ends = [{"number": i.number, "expiry": i.new_expiry.isoformat()} for i in mine if i.kind == "did" and i.number and i.new_expiry is not None]
        if new_ends:
            try:
                rpc.call(token, "scheduler_voicelink_expiries_set", {"p_items": new_ends})   # right after the payment (review C1)
            except Exception as exc:  # noqa: BLE001 - the next pass writes them
                log.warning("voicelink_renewals ends_failed %s", exc.__class__.__name__)
        return told, True, False, None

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
    renewals = Renewals(api, RenewalSettings(mode=mode, max_inr=float(settings.voicelink_renew_max_inr), wallet_floor_inr=float(settings.voicelink_renew_wallet_floor_inr), month_max_inr=float(settings.voicelink_renew_month_max_inr)), team, now, client) if mode != "off" else None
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
