"""The number picker's service (28 Nov 2026): what an Owner may see and do about picking a phone number. The platform rules (switch, plan, daily cap, one purchase per number) are the database's; the wallet floor and the
price limits are the buyer's; this module only joins them in the right order and says every refusal as a closed word.

A customer is shown a number and its type, NEVER a price (ours or VoiceLink's)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Protocol, cast
from zoneinfo import ZoneInfo

from app.numbers.buyer import TYPES, BuyerSettings, PickerRefused, buy
from app.rpc_base import RpcClient
from app.telephony.voicelink_api import VoicelinkApi, VoicelinkError
from app.tenancy.repository import Forbidden, RepositoryError

log = logging.getLogger("app.numbers.service")
INDIA = ZoneInfo("Asia/Kolkata")
PAGE = 20


class PickerBlocked(RepositoryError):
    """The picker will not do this now. `reason` is a closed word: not_on_plan (the workspace's number limit), paused, daily_limit, number_taken, credits_needed, wallet_low, unavailable."""

    reason = "unavailable"

    def __init__(self, reason: str | None = None) -> None:
        super().__init__(reason or self.reason)
        if reason and type(self) is PickerBlocked:   # the classes below keep their own word: RpcClient hands them the SQL code ("SM934"), which is no word for the screen
            self.reason = reason


class RenewalRefused(RepositoryError):
    """Stop / keep / renew now refused (number renewal part 4). `reason`: held (a number waiting for credits cannot stop renewing), no_rent (rent not on for it),
    credits_short (Renew now: `short_paise` is what the credits lack)."""

    reason = "no_rent"
    carries_detail = True
    detail: str | None = None

    @property
    def short_paise(self) -> int | None:
        d = self.detail or ""
        return int(d[6:]) if d.startswith("short_") and d[6:].isdigit() else None


class RenewalHeld(RenewalRefused):
    reason = "held"


class RenewalNoRent(RenewalRefused):
    reason = "no_rent"


class RenewalCreditsShort(RenewalRefused):
    reason = "credits_short"


class RenewalReleased(RenewalRefused):
    reason = "released"


class NotOnPlan(PickerBlocked):
    reason = "not_on_plan"


class AlreadyHasNumber(PickerBlocked):
    reason = "already_has_number"


class Paused(PickerBlocked):
    reason = "paused"


class DailyLimit(PickerBlocked):
    reason = "daily_limit"


class NumberTaken(PickerBlocked):
    reason = "number_taken"


class CreditsNeeded(PickerBlocked):
    reason = "credits_needed"


class NumberRepository(Protocol):
    def check(self, token: str, tenant_id: uuid.UUID) -> str | None: ...
    def begin(self, token: str, tenant_id: uuid.UUID, number: str, kind: str) -> uuid.UUID: ...
    def finish(self, token: str, claim_id: uuid.UUID, state: str, reason: str | None = None, cost_paise: int | None = None, order_number: str | None = None) -> None: ...
    def attach(self, token: str, claim_id: uuid.UUID) -> dict[str, Any]: ...
    def listing(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def history(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]: ...
    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def stock_alert_set(self, token: str, tenant_id: uuid.UUID, kind: str, enabled: bool) -> dict[str, Any]: ...


class RenewalRepository(Protocol):
    """The customer's renewal buttons (number renewal part 4): a repository that has them (the PostgREST one does; older fakes need not)."""

    def renewal_set(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID, renew: bool) -> dict[str, Any]: ...
    def renew_now(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestNumberRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None, server_token: Callable[[], str] | None = None, from_request: bool = False) -> None:
        self._server_token = server_token
        self._from_request = from_request
        self._rpc = RpcClient(rest_url, anon_key, {"SM931": NotOnPlan, "SM932": AlreadyHasNumber, "SM933": Paused, "SM934": DailyLimit, "SM935": NumberTaken, "SM936": CreditsNeeded,
                                                     "SM976": RenewalHeld, "SM977": RenewalNoRent, "SM978": RenewalCreditsShort, "SM979": RenewalReleased}, client=client)

    def check(self, token: str, tenant_id: uuid.UUID) -> str | None:
        out = self._rpc.call(token, "number_claim_check", {"p_tenant_id": str(tenant_id)})
        return str(out) if out else None

    def begin(self, token: str, tenant_id: uuid.UUID, number: str, kind: str) -> uuid.UUID:
        return uuid.UUID(str(self._rpc.call(token, "number_claim_begin", {"p_tenant_id": str(tenant_id), "p_number": number, "p_kind": kind})))

    def can_report(self) -> bool:
        """May this process tell the database how a number purchase ended? The database takes that from a server identity only."""
        return not self._from_request or self._server_token is not None

    def finish(self, token: str, claim_id: uuid.UUID, state: str, reason: str | None = None, cost_paise: int | None = None, order_number: str | None = None) -> None:
        if self._server_token is not None:
            token = self._server_token()
        self._rpc.call(token, "number_claim_finish", {"p_id": str(claim_id), "p_state": state, "p_reason": reason, "p_cost_paise": cost_paise, "p_order_number": order_number})

    def attach(self, token: str, claim_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "number_claim_attach", {"p_id": str(claim_id)})

    def history(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "number_history", {"p_tenant_id": str(tenant_id), "p_number_id": str(number_id)})

    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "number_stock_alerts_get", {"p_tenant_id": str(tenant_id)})

    def stock_alert_set(self, token: str, tenant_id: uuid.UUID, kind: str, enabled: bool) -> dict[str, Any]:
        return self._rpc.object(token, "number_stock_alert_set", {"p_tenant_id": str(tenant_id), "p_kind": kind, "p_enabled": enabled})

    def renewal_set(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID, renew: bool) -> dict[str, Any]:
        return self._rpc.object(token, "number_renewal_set", {"p_tenant_id": str(tenant_id), "p_number_id": str(number_id), "p_renew": renew})

    def renew_now(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "number_renew_now", {"p_tenant_id": str(tenant_id), "p_number_id": str(number_id)})

    def listing(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        out = self._rpc.call(token, "numbers_list", {"p_tenant_id": str(tenant_id)})
        return [r for r in out if isinstance(r, dict)] if isinstance(out, list) else []


def display(number: str) -> str:
    """+919876543210 -> +91 98765 43210 (never anything else of the number is hidden: it is the business's own line)."""
    digits = number[3:] if number.startswith("+91") else number.lstrip("+")
    return f"+91 {digits[:5]} {digits[5:]}" if len(digits) == 10 else number


def list_numbers(repo: NumberRepository, kyc: Any, token: str, tenant_id: uuid.UUID, *, live: bool = False) -> list[dict[str, Any]]:
    """The workspace's own numbers (the `numbers_list` RPC, a member's token). No VoiceLink login is needed to read them: it is a database read.

    `takes_real_calls` (audit 15, 22 Dec 2026): a real caller who rings this number reaches the assistant now = this deployment is TELEPHONY_MODE=live AND the number's calls are on (the database's state `calls_on`:
    inbound_on, and not a bought number the phone network is still switching on) AND the business is not waiting for its KYC (`kyc_pending`, read only with KYC_PER_CLIENT, as the live call refuses it:
    app/telephony/inbound_store.py). Display only: nothing is switched by it."""
    rows = repo.listing(token, tenant_id)   # (first: who may see the numbers is the database's own rule)
    kyc_known = True
    try:
        # fast-reads (30 Dec 2026): the page shows the STORED verification (the worker refreshes it every tick; one bounded live check per shop per 5 minutes), never a VoiceLink wait on each load or poll
        shown = getattr(kyc, "shown_as", None) if kyc is not None else None
        if shown is not None:
            has, verified = shown(token, tenant_id)
            pending = has and not verified
        else:
            pending = kyc is not None and not kyc.verified(token, tenant_id) and kyc.has_client(token, tenant_id)
    except Forbidden:   # only an Owner or Admin may read the business's verification (business_client_get): a Sales or Viewer member still sees the numbers, with the state the database holds
        pending, kyc_known = False, False   # (`takes_real_calls` is then null where it would have been true: unknown, never a "yes" that was not checked)
    out = []
    for r in rows:
        takes, why = real_calls(live=live, state=r.get("state"), pending=pending, kyc_known=kyc_known)
        out.append({"id": r.get("id"), "number": r["number"], "display": display(str(r["number"])), "type": r.get("kind") or "mobile", "state": "kyc_pending" if pending else r.get("state"), "ready_hint": r.get("ready_hint"), "monthly_price_paise": r.get("monthly_price_paise"), "paid_until": r.get("paid_until"), "renews": r.get("renews", True) is not False, "label": r.get("label"),
                    "takes_real_calls": takes, "takes_real_calls_reason": why, **renewal_plan(r)})
    return out


def renewal_plan(row: dict[str, Any]) -> dict[str, Any]:
    """(number renewal part 2) the keys the web's renewal card reads, only for a number with a rent row (paid_until known): lifecycle active | ending | held,
    renewal on | off, renews_on / ends_on (India dates), rent_text. `rent_status` comes from the database (998902); without it (an older database) it counts as active."""
    paid_until = row.get("paid_until")
    if not paid_until or not row.get("id"):
        return {}
    try:
        day = datetime.fromisoformat(str(paid_until)).astimezone(INDIA).date().isoformat()
    except ValueError:
        return {}
    renews = row.get("renews", True) is not False
    held = row.get("rent_status") == "held"
    price = row.get("monthly_price_paise")
    out: dict[str, Any] = {"lifecycle": "held" if held else ("active" if renews else "ending"), "renewal": "on" if renews else "off"}
    if renews and not held:
        out["renews_on"] = day
    if not renews:
        out["ends_on"] = day
    if isinstance(price, int) and not isinstance(price, bool):
        out["rent_text"] = f"₹{price // 100:,} a month" if price % 100 == 0 else f"₹{price / 100:,.2f} a month"
    if row.get("rent_state") in ("active", "due_soon", "grace", "held", "released"):
        out["rent_state"] = row["rent_state"]   # computed by the database (998902)
    if isinstance(row.get("release_on"), str):
        out["release_on"] = row["release_on"]
    return out


def real_calls(*, live: bool, state: Any, pending: bool, kyc_known: bool) -> tuple[bool | None, str | None]:
    """(takes_real_calls, takes_real_calls_reason). False with the first reason that holds: `not_live` (a sandbox deployment), `kyc_pending` (the business waits for its KYC), `calls_off` (the number's calls are
    not on yet or switched off). Null with no reason when only the KYC is unknown (a Sales or Viewer member may not read it). True with no reason otherwise. The wallet's own inbound stop (app.wallet_gate) is not
    readable with a member's token, so it is not part of this answer."""
    if not live:
        return False, "not_live"
    if pending:
        return False, "kyc_pending"
    if state != "calls_on":
        return False, "calls_off"
    if not kyc_known:
        return None, None
    return True, None


class NumberListing:
    """Reads a workspace's numbers and nothing else. It exists apart from `NumberService` (which buys numbers and needs the VoiceLink login, the picker's settings and PHONE_PICKER on): the page that shows a
    business its own number must not depend on any of that (a workspace whose number was set up by hand has the number but no picker)."""

    def __init__(self, repo: NumberRepository, kyc: Any = None, *, live: bool = False) -> None:
        self._repo, self._kyc = repo, kyc
        self._live = live   # TELEPHONY_MODE=live: a caller is a real caller (`takes_real_calls`)

    def numbers(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return list_numbers(self._repo, self._kyc, token, tenant_id, live=self._live)

    def rent_rows(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        """The numbers' rent facts only ({monthly_price_paise, paid_until, renews}) for the balance's next-rent line: ONE database read (`numbers_list`), never the business verification and never
        VoiceLink (every page frame reads the balance, so a slow provider must not slow it)."""
        return [{"monthly_price_paise": r.get("monthly_price_paise"), "paid_until": r.get("paid_until"), "renews": r.get("renews", True) is not False} for r in self._repo.listing(token, tenant_id)]

    def history(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.history(token, tenant_id, number_id)

    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.stock_alerts(token, tenant_id)

    def stock_alert_set(self, token: str, tenant_id: uuid.UUID, kind: str, enabled: bool) -> dict[str, Any]:
        return self._repo.stock_alert_set(token, tenant_id, kind, enabled)

    def renewal_set(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID, renew: bool) -> dict[str, Any]:
        return cast(RenewalRepository, self._repo).renewal_set(token, tenant_id, number_id, renew)

    def claim_check(self, token: str, tenant_id: uuid.UUID) -> str | None:
        """Why another number cannot be added now (null: it can). Owner or Admin only (the database refuses others)."""
        return self._repo.check(token, tenant_id)

    def renew_now(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        return cast(RenewalRepository, self._repo).renew_now(token, tenant_id, number_id)


@dataclass(frozen=True)
class Offer:
    number: str
    display: str
    type: str


@dataclass(frozen=True)
class Claimed:
    number: str
    display: str
    type: str
    state: str   # "getting_ready" (bought and set up; the phone network is switching it on, a working call makes it ready) or "kyc_pending"


class NumberService:
    def __init__(
        self,
        repo: NumberRepository,
        api: VoicelinkApi,
        buyer: BuyerSettings,
        *,
        alert: Callable[[str], None] | None = None,
        kyc: Any = None,
        live: bool = False,
    ) -> None:
        self._repo, self._api, self._buyer, self._alert = repo, api, buyer, alert
        self._kyc = kyc   # KYC_PER_CLIENT (app/business_kyc): the workspace's own VoiceLink client; buy first, verify after
        self._live = live   # TELEPHONY_MODE=live (`takes_real_calls` on the list)

    def numbers(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return list_numbers(self._repo, self._kyc, token, tenant_id, live=self._live)

    def history(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.history(token, tenant_id, number_id)

    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.stock_alerts(token, tenant_id)

    def stock_alert_set(self, token: str, tenant_id: uuid.UUID, kind: str, enabled: bool) -> dict[str, Any]:
        return self._repo.stock_alert_set(token, tenant_id, kind, enabled)

    def renewal_set(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID, renew: bool) -> dict[str, Any]:
        return cast(RenewalRepository, self._repo).renewal_set(token, tenant_id, number_id, renew)

    def claim_check(self, token: str, tenant_id: uuid.UUID) -> str | None:
        """Why another number cannot be added now (null: it can). Owner or Admin only (the database refuses others)."""
        return self._repo.check(token, tenant_id)

    def renew_now(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        return cast(RenewalRepository, self._repo).renew_now(token, tenant_id, number_id)

    def available(self, token: str, tenant_id: uuid.UUID, kind: str, prefix: str, page: int = 1) -> tuple[list[Offer], bool]:
        reason = self._repo.check(token, tenant_id)
        if reason:
            raise PickerBlocked(reason)
        did_type = TYPES.get(kind)
        if did_type is None:
            raise PickerBlocked("unavailable")
        try:
            rows = self._api.available_dids(did_type=did_type, prefix=prefix, per_page=PAGE + 1, page=max(1, page))
        except VoicelinkError as exc:
            log.warning("number_picker list_failed reason=%s", exc.reason)
            raise PickerBlocked("unavailable") from None
        return [Offer(r.number, display(r.number), kind) for r in rows[:PAGE]], len(rows) > PAGE

    def claim(self, token: str, tenant_id: uuid.UUID, number: str, kind: str, *, email: str = "", name: str = "") -> Claimed:
        """Verify first, then buy (KYC_PER_CLIENT; the owner's decision of 26 Nov 2026: the only path for a NEW number). The workspace's own VoiceLink client must already be VERIFIED; otherwise 409 `kyc_required` (the verify page)
        before anything is locked, paid or recorded. The number is bought from our wallet for that client and attached with calls ON. `kyc_pending` survives only for a number bought under the earlier buy-first rule."""
        buyer = self._buyer
        pending = False   # kept for the shape of the answer: a NEW number is never bought while the business is unverified (26 Nov 2026); only rows bought earlier can still be `kyc_pending`
        if self._kyc is not None:
            client_id = self._kyc.client_for(token, tenant_id)   # the workspace's own client, only when its KYC is complete: nothing is made or bought for an unverified one
            if client_id is None:
                raise PickerBlocked("kyc_required")
            buyer = replace(buyer, client_id=client_id)
        if not getattr(self._repo, "can_report", lambda: True)():   # nothing is bought that could not be recorded
            raise PickerBlocked("unavailable")
        claim_id = self._repo.begin(token, tenant_id, number, kind)   # every platform rule, atomically, or a closed refusal
        try:
            bought = buy(self._api, buyer, number, kind)
        except PickerRefused as refused:
            self._repo.finish(token, claim_id, "failed", refused.reason)
            if refused.reason in ("wallet_low", "vendor_unavailable"):
                self._tell(f"Number picker: a purchase was stopped ({refused.reason}). " + ("Top up the VoiceLink wallet." if refused.reason == "wallet_low" else "Check VoiceLink's purchase list: an order may have gone through."))
            word = {"number_taken": "number_taken", "wallet_low": "wallet_low", "kyc_required": "kyc_required"}.get(refused.reason, "unavailable")
            raise PickerBlocked(word) from None
        self._repo.finish(token, claim_id, bought.stage, None, round(bought.cost_inr * 100), bought.order_number)
        if self._kyc is not None and hasattr(self._kyc, "reserve_applied"):
            self._kyc.reserve_applied(token, tenant_id)   # the first month held at the calling-account step is now the number fee
        if bought.complete:
            self._repo.attach(token, claim_id)
            return Claimed(bought.number, display(bought.number), kind, "kyc_pending" if pending else "getting_ready")   # "ready" only after a working call proves the number (numbers_list says so)
        if pending and bought.kyc_refused:   # paid, but VoiceLink wants the client's KYC before it maps the number: the number is ours; the team finishes the set-up once the business is verified
            self._tell("Number picker: a number was bought for a business whose KYC is not complete and VoiceLink would not map it yet. Map it to the client and point it at the bot after approval.")
            return Claimed(bought.number, display(bought.number), kind, "kyc_pending")
        self._tell(f"Number picker: a number was bought but its set-up stopped at '{bought.stage}'. Finish it in the VoiceLink portal (give it to the client, then point it at the bot).")
        return Claimed(bought.number, display(bought.number), kind, "getting_ready")

    def _tell(self, detail: str) -> None:
        if self._alert is not None:
            try:
                self._alert(detail)
            except Exception as exc:  # noqa: BLE001 - only the class is logged; a failed alert never spoils the answer
                log.warning("number_picker alert_failed %s", exc.__class__.__name__)
