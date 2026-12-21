"""Staff console: telephony stock and provider expiry dates (docs/contracts/admin-numbers-channels.md; migration 998280).

`GET /v1/admin/telephony/stock` answers the provider side in one read: the free channels and the provider balance the worker last RECORDED (with when), the low-balance limit, and, read live with the VoiceLink login,
the numbers for sale (mobile and landline counts), our VoiceLink wallet and our own numbers with the dates VoiceLink gives. Anything not known is null with a plain `reason`; a missing login or an unreachable VoiceLink is never an
error. The database is asked FIRST (it refuses anyone who is not staff before VoiceLink is touched). Nothing of VoiceLink is stored; its answer is kept 60 seconds so a staff page does not hammer it.
The expiry dates are listed, set and removed here (owner staff, a reason, one staff log row)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.admin.service import ERRORS as ADMIN_ERRORS
from app.numbers.service import display
from app.rpc_base import RpcClient
from app.telephony.voicelink_api import VoicelinkError

log = logging.getLogger("app.admin_numbers")
IST = timezone(timedelta(hours=5, minutes=30))
PAGE = 100   # the most numbers asked of VoiceLink for one count: 100 is said as "at least"
Provider = Literal["voicelink", "exotel", "plivo", "other"]
Kind = Literal["did", "client", "channel", "other"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^<>]+$")]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpiryOut(_Out):
    id: uuid.UUID
    provider: Provider
    kind: Kind
    label: str
    expires_on: str
    days_left: int
    state: Literal["ok", "warn", "soon", "past"] | None = None   # warn = 14 days or less, soon = 7 days or less, past = the date has gone


class ExpiriesOut(_Out):
    items: list[ExpiryOut]


class ExpiryIn(_Out):
    provider: Provider
    kind: Kind
    label: Label
    expires_on: str   # YYYY-MM-DD
    reason: Reason


class ExpiryRemoveIn(_Out):
    reason: Reason


class ForSaleOut(_Out):
    mobile: int | None
    landline: int | None
    at_least: bool   # true when VoiceLink may have more than the counts (a count stops at 100)
    seen_at: datetime


class OurNumberOut(_Out):
    display: str
    type: str | None
    expires_on: str | None
    days_left: int | None
    expired: bool
    in_use: bool   # a client holds it at VoiceLink


class TelephonyStockOut(_Out):
    free_channels: int | None            # what the worker last saw (the figure behind the low-channel alert)
    channels_seen_at: datetime | None
    wallet_inr: float | None             # the provider balance the worker last recorded (the daily balance check), rupees
    wallet_seen_at: datetime | None
    wallet_provider: Literal["plivo", "voicelink"] | None
    low_limit_inr: int                   # below this the staff alert fires
    numbers_for_sale: ForSaleOut | None  # null when the VoiceLink login is missing or VoiceLink did not answer
    voicelink_wallet_inr: float | None   # our VoiceLink wallet, read live (rupees; null when not INR or not read)
    voicelink_free_channels: int | None  # read live
    our_numbers: list[OurNumberOut]
    voicelink_reason: Literal["not_set_up", "unreachable"] | None   # why the live figures are empty


class Repository(Protocol):
    def stock_db(self, token: str) -> dict[str, Any]: ...
    def expiries(self, token: str) -> dict[str, Any]: ...
    def expiry_set(self, token: str, body: ExpiryIn) -> dict[str, Any]: ...
    def expiry_remove(self, token: str, expiry_id: uuid.UUID, reason: str) -> dict[str, Any]: ...


class PostgrestRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, ADMIN_ERRORS, client=client)

    def stock_db(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_telephony_stock_db", {})

    def expiries(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_provider_expiries_list", {})

    def expiry_set(self, token: str, body: ExpiryIn) -> dict[str, Any]:
        return self._rpc.object(token, "admin_provider_expiry_set", {"p_provider": body.provider, "p_kind": body.kind, "p_label": body.label, "p_expires_on": body.expires_on, "p_reason_text": body.reason})

    def expiry_remove(self, token: str, expiry_id: uuid.UUID, reason: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_provider_expiry_remove", {"p_id": str(expiry_id), "p_reason_text": reason})


def _date(value: object) -> str | None:
    """VoiceLink's own date ("2026-12-31" or "2026-12-31 23:59:59") as a calendar day, or None."""
    text = str(value or "").strip()[:10]
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


class Live:
    """What is read from VoiceLink in one go: every figure on its own; one that cannot be read stays None."""

    def __init__(self) -> None:
        self.reached = False
        self.wallet_inr: float | None = None
        self.channels: int | None = None
        self.mobile: int | None = None
        self.landline: int | None = None
        self.numbers: list[OurNumberOut] = []
        self.at_least = False


def read_live(api: Any, today: str) -> Live:
    out = Live()
    try:
        w = api.wallet()
        out.reached = True
        out.wallet_inr = round(float(w.balance), 2) if w.currency == "INR" else None
    except VoicelinkError:
        pass
    out.channels = api.free_channels()
    for attr, did_type in (("mobile", 2), ("landline", 3)):
        try:
            rows = api.available_dids(did_type=did_type, per_page=PAGE)
            setattr(out, attr, len(rows))
            out.at_least = out.at_least or len(rows) >= PAGE
            out.reached = True
        except VoicelinkError:
            pass
    try:
        for row in api.purchased_dids():
            digits = "".join(c for c in str(row.get("did_number") or "") if c.isdigit())
            if not digits:
                continue
            day = _date(row.get("expiry_date"))
            left = (datetime.fromisoformat(day).date() - datetime.fromisoformat(today).date()).days if day else None
            out.numbers.append(OurNumberOut(display=display("+" + digits), type=str(row.get("type_label") or "") or None, expires_on=day, days_left=left,
                                            expired=bool(row.get("is_expired")) or (left is not None and left < 0), in_use=bool(row.get("client_id"))))
        out.reached = True
    except VoicelinkError:
        pass
    out.numbers.sort(key=lambda n: (n.expires_on is None, n.expires_on or ""))
    return out


class AdminNumbersService:
    def __init__(self, repo: Repository, voicelink: Any | None, *, low_limit_inr: int = 300, clock: Callable[[], float] = time.monotonic, wallet_provider: Literal["plivo", "voicelink"] = "plivo") -> None:
        self._wallet_provider = wallet_provider   # whose balance the daily check reads (its old name says Plivo; since 24 Nov it is VoiceLink's)
        self._repo, self._api, self._low, self._clock = repo, voicelink, low_limit_inr, clock
        self._cache: tuple[float, Live, datetime] | None = None

    def _live(self) -> tuple[Live | None, datetime | None, str | None]:
        if self._api is None:
            return None, None, "not_set_up"
        now = self._clock()
        if self._cache is not None and now - self._cache[0] < 60:
            return self._cache[1], self._cache[2], None
        try:
            live = read_live(self._api, datetime.now(IST).date().isoformat())
        except Exception as exc:  # noqa: BLE001 - only the class is logged; a staff page never fails for the provider
            log.warning("admin numbers: VoiceLink could not be read (%s)", exc.__class__.__name__)
            return None, None, "unreachable"
        if not live.reached:
            return None, None, "unreachable"
        seen = datetime.now(UTC)
        self._cache = (now, live, seen)
        return live, seen, None

    def stock(self, token: str) -> TelephonyStockOut:
        db = self._repo.stock_db(token)   # first: the database refuses anyone who is not staff before VoiceLink is asked
        live, seen, reason = self._live()
        wallet = db.get("wallet_inr")
        return TelephonyStockOut(
            free_channels=db.get("free_channels"), channels_seen_at=db.get("channels_seen_at"),
            wallet_inr=float(wallet) if wallet is not None else None, wallet_seen_at=db.get("wallet_seen_at"), wallet_provider=self._wallet_provider if wallet is not None else None,
            low_limit_inr=self._low,
            numbers_for_sale=ForSaleOut(mobile=live.mobile, landline=live.landline, at_least=live.at_least, seen_at=seen) if live is not None and seen is not None and (live.mobile is not None or live.landline is not None) else None,
            voicelink_wallet_inr=live.wallet_inr if live is not None else None, voicelink_free_channels=live.channels if live is not None else None,
            our_numbers=live.numbers if live is not None else [], voicelink_reason=reason,  # type: ignore[arg-type]
        )

    def expiries(self, token: str) -> ExpiriesOut:
        return ExpiriesOut.model_validate(self._repo.expiries(token))

    def expiry_set(self, token: str, body: ExpiryIn) -> ExpiryOut:
        got = self._repo.expiry_set(token, body)
        left = int(got["days_left"])
        return ExpiryOut(id=got["id"], provider=got["provider"], kind=got["kind"], label=got["label"], expires_on=str(got["expires_on"]), days_left=left,
                         state="past" if left < 0 else "soon" if left <= 7 else "warn" if left <= 14 else "ok")

    def expiry_remove(self, token: str, expiry_id: uuid.UUID, body: ExpiryRemoveIn) -> dict[str, bool]:
        self._repo.expiry_remove(token, expiry_id, body.reason)
        return {"removed": True}
