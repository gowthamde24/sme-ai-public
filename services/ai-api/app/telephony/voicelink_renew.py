"""VoiceLink renewals, read and (as a fallback) paid (18 Dec 2026). The reads and the two POSTs of VoiceLink's reseller renewal API, as small functions over a `VoicelinkApi` (they use its `_request`, so the client itself is untouched).

What VoiceLink's own documentation says (Developer Hub, "Renewals"): numbers and channels are bought with auto_renew ON and VoiceLink then renews them from our wallet; a release or a plan change can switch it off. `GET reseller/renew/list` shows each
active DID and channel purchase with its `auto_renew` flag, its expiry and the renewal cost; `POST reseller/renew/summary` prices a choice of PURCHASE ids (not DID ids); `POST reseller/renew/confirm` renews them atomically from our wallet at a flat
monthly rate. Nothing here is called by the app; only the worker job in app/voicelink_supply.py, behind VOICELINK_RENEWALS (off).

`evaluate` turns what was read into closed words only (no number, no id, no name): the staff alert and the log say the word and a count."""

# ruff: noqa: E501

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal

from app.telephony.voicelink_api import VoicelinkApi, VoicelinkError

ALERT_DAYS = 10          # an item that expires within this many days and is not set to renew is told to the team
FALLBACK_DAYS = 3        # the explicit renewal (VOICELINK_RENEWALS=renew) only touches what expires within this many days
WARNINGS = ("auto_renew_off", "expires_soon", "wallet_short_10d", "wallet_short_3d", "wallet_short_next")   # the closed words the team is told

Kind = Literal["did", "channel"]


@dataclass(frozen=True)
class Renewable:
    kind: Kind
    purchase_id: int
    expiry: date | None
    auto_renew: bool | None        # None = VoiceLink did not say
    cost_inr: float                # what renewing it costs from our wallet (never shown to a customer)
    last4: str = ""                # a number's last four digits for a log line; never more
    number: str = ""               # the whole business number (+91…) for the customer check in the database; never logged
    new_expiry: date | None = None # the end after a renewal, as VoiceLink says (written down right after a payment)


@dataclass(frozen=True)
class Finding:
    word: str
    count: int


def parse_date(value: Any) -> date | None:
    """VoiceLink writes dates as `31 Mar 2026` in the renewal list and `2026-03-31` in the purchased list."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    for form, width in (("%Y-%m-%d", 10), ("%d %b %Y", None), ("%d %B %Y", None)):
        try:
            return datetime.strptime(text[:width] if width else text, form).date()
        except ValueError:
            continue
    return None


def _flag(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in ("0", "1", "true", "false", "yes", "no"):
        return value.strip().lower() in ("1", "true", "yes")
    return None


def _money(value: Any) -> float:
    try:
        return max(float(value), 0.0)
    except (TypeError, ValueError):
        return 0.0


def _int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def renewable_items(api: VoicelinkApi) -> list[Renewable]:
    """`GET /reseller/renew/list`: the active DID and channel purchases that can be renewed, with their auto_renew flag, expiry and cost."""
    data = api._request("GET", "/reseller/renew/list")
    out: list[Renewable] = []
    if not isinstance(data, dict):
        return out
    kinds: tuple[tuple[str, Kind], ...] = (("dids", "did"), ("channels", "channel"))
    for key, kind in kinds:
        rows = data.get(key)
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            purchase_id = _int(row.get("purchase_id"))
            if purchase_id is None:
                continue
            digits = "".join(c for c in str(row.get("did_number") or "") if c.isdigit())
            out.append(Renewable(kind=kind, purchase_id=purchase_id, expiry=parse_date(row.get("old_expiry")), auto_renew=_flag(row.get("auto_renew")), cost_inr=_money(row.get("renewal_cost")), new_expiry=parse_date(row.get("new_expiry")), number=("+91" + digits[-10:]) if len(digits) >= 10 else "", last4=digits[-4:]))
    return out


def purchased_dids_with_flags(api: VoicelinkApi) -> list[dict[str, Any]]:
    """`GET /reseller/did/purchased` (first 100): [{id, did_last4, expiry, auto_renew, client_id}] for a diagnosis; no full number is kept."""
    data = api._request("GET", "/reseller/did/purchased", params={"per_page": 100})
    rows = data.get("data") if isinstance(data, dict) else None
    out: list[dict[str, Any]] = []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            out.append({"id": _int(row.get("id")), "did_last4": "".join(c for c in str(row.get("did_number") or "") if c.isdigit())[-4:], "expiry": parse_date(row.get("expiry_date")), "auto_renew": _flag(row.get("auto_renew")), "client_id": _int(row.get("client_id"))})
    return out


@dataclass(frozen=True)
class RenewSummary:
    total_inr: float
    wallet_inr: float
    did_ids: frozenset[int]
    channel_ids: frozenset[int]


def renew_summary(api: VoicelinkApi, did_purchase_ids: list[int], channel_purchase_ids: list[int]) -> RenewSummary:
    """`POST /reseller/renew/summary`: what renewing exactly these purchases costs and which purchases the answer prices (the caller compares them with what it asked)."""
    data = api._request("POST", "/reseller/renew/summary", json_body={"did_purchase_ids": [int(i) for i in did_purchase_ids], "channel_purchase_ids": [int(i) for i in channel_purchase_ids]})
    if not isinstance(data, dict):
        raise VoicelinkError("server")

    def ids(key: str) -> frozenset[int]:
        rows = data.get(key)
        return frozenset(i for i in (_int(r.get("purchase_id")) for r in rows if isinstance(r, dict)) if i is not None) if isinstance(rows, list) else frozenset()

    return RenewSummary(total_inr=_money(data.get("total")), wallet_inr=_money(data.get("wallet_balance")), did_ids=ids("did_items"), channel_ids=ids("channel_items"))


def renew_confirm(api: VoicelinkApi, did_purchase_ids: list[int], channel_purchase_ids: list[int], *, renew_for_client: bool = True) -> str:
    """`POST /reseller/renew/confirm`: THE PAYMENT (atomic, from our wallet). `renew_for_client` also extends the client's own expiry and puts the number back to assigned. Returns VoiceLink's order word (RNW-...)."""
    data = api._request("POST", "/reseller/renew/confirm", json_body={"did_purchase_ids": [int(i) for i in did_purchase_ids], "channel_purchase_ids": [int(i) for i in channel_purchase_ids], "renew_for_client": bool(renew_for_client)})
    return str(data.get("order_number") or "renewed")[:40] if isinstance(data, dict) else "renewed"


def evaluate(items: list[Renewable], wallet_balance: float, today: date, floor: float) -> list[Finding]:
    """What the team should hear, as closed words with counts.

    auto_renew_off      an item expires within ALERT_DAYS and VoiceLink says auto_renew is off (the one flag we cannot set ourselves)
    expires_soon        an item expires within FALLBACK_DAYS (whatever its flag says): the fallback renewal looks at these
    wallet_short_10d    what expires within 10 days costs more than the wallet holds above the floor
    wallet_short_3d     the same for 3 days (a second, louder alert)
    wallet_short_next   what every item here costs for a month more than the wallet holds above the floor (after any purchase or renewal)
    The wallet itself is VoiceLink's money: topping it up is a payment only the owner makes."""
    found: list[Finding] = []
    horizon10, horizon3 = today + timedelta(days=ALERT_DAYS), today + timedelta(days=FALLBACK_DAYS)
    due10 = [i for i in items if i.expiry is not None and i.expiry <= horizon10]
    due3 = [i for i in items if i.expiry is not None and i.expiry <= horizon3]
    off = [i for i in due10 if i.auto_renew is False]
    if off:
        found.append(Finding("auto_renew_off", len(off)))
    if due3:
        found.append(Finding("expires_soon", len(due3)))
    room = wallet_balance - floor
    if due10 and sum(i.cost_inr for i in due10) > room:
        found.append(Finding("wallet_short_10d", len(due10)))
    if due3 and sum(i.cost_inr for i in due3) > room:
        found.append(Finding("wallet_short_3d", len(due3)))
    if items and sum(i.cost_inr for i in items) > room:
        found.append(Finding("wallet_short_next", len(items)))
    return found


__all__ = ["ALERT_DAYS", "FALLBACK_DAYS", "WARNINGS", "Finding", "RenewSummary", "Renewable", "evaluate", "parse_date", "purchased_dids_with_flags", "renew_confirm", "renew_summary", "renewable_items"]
