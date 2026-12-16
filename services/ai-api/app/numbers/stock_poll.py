"""Tell the Owner once when mobile numbers are for sale again (16 Dec 2026; NUMBER_RENEWAL, off; contract docs/contracts/number-stock.md).

The worker, at most every 15 minutes AND only while some workspace has the tick ON, asks VoiceLink for ONE mobile number (a read: nothing is locked, bought or called). When there is one, each waiting workspace's
Owners (confirmed sign-in addresses only) get one short e-mail, and only after every send of that workspace went is its tick turned off ("told once"). A failed send leaves the tick on and is tried at the next
poll; a VoiceLink that cannot be reached tells nobody and changes nothing. The mail names no number (numbers can be gone by the time it is read) and carries no price."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any, Protocol

from app.billing.mail import Email, EmailSender, to_html
from app.numbers.buyer import TYPES
from app.rpc_base import RpcClient
from app.telephony.voicelink_api import VoicelinkError

log = logging.getLogger("app.numbers.stock_poll")
EVERY_SECONDS = 900.0


class StockReader(Protocol):
    def available_dids(self, *, did_type: int, prefix: str = "", months: int = 1, per_page: int = 20, page: int = 1) -> list[Any]: ...


class WaitingRepository(Protocol):
    def due(self, token: str) -> list[dict[str, Any]]: ...
    def done(self, token: str, tenant_id: uuid.UUID) -> None: ...


class PostgrestWaiting:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = client if client is not None else RpcClient(rest_url, anon_key)

    def due(self, token: str) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_number_stock_alerts_due", {"p_kind": "mobile", "p_limit": 50})

    def done(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.object(token, "scheduler_number_stock_alert_done", {"p_tenant_id": str(tenant_id), "p_kind": "mobile"})


def compose(item: dict[str, Any], to: str, base_url: str | None, day: str) -> Email:
    tenant = uuid.UUID(str(item["tenant_id"]))
    business = str(item.get("tenant_name") or "your workspace")
    lines = [f"Mobile numbers are for sale again for {business}.", "You asked us to tell you. Numbers can sell out quickly, so choose one soon."]
    if base_url and base_url.startswith("https://"):
        lines.append(f"Choose a number (sign-in needed): {base_url.rstrip('/')}/app/tenants/{tenant}/phone-number")
    lines.append("We will not write about this again unless you ask us to.")
    signoff = "Stack19"
    digest = hashlib.sha256(f"{tenant}\x1f{to}\x1f{day}".encode()).hexdigest()[:24]
    return Email(to=to, subject="Mobile numbers are available again", body="\n\n".join([*lines, signoff]) + "\n", html=to_html(lines, signoff), idempotency_key=f"number-stock:{tenant}:{digest}")


class StockPoll:
    def __init__(self, repository: WaitingRepository, api: StockReader, sender: EmailSender, base_url: str | None, *, clock: Callable[[], float] = time.monotonic, today: Callable[[], str] = lambda: time.strftime("%Y-%m-%d", time.gmtime())) -> None:
        self._repo, self._api, self._sender, self._base, self._clock, self._today = repository, api, sender, base_url, clock, today
        self._last: float | None = None

    def run(self, token: str) -> int:
        """How many workspaces were told in this run (0 when it was not time, nobody waits, there is no stock or VoiceLink did not answer)."""
        now = self._clock()
        if self._last is not None and now - self._last < EVERY_SECONDS:
            return 0
        self._last = now
        waiting = self._repo.due(token)
        if not waiting:
            return 0
        try:
            stock = self._api.available_dids(did_type=TYPES["mobile"], per_page=1)
        except VoicelinkError as exc:
            log.warning("number stock poll: VoiceLink did not answer (%s)", exc.reason)
            return 0
        if not stock:
            return 0
        told = 0
        for item in waiting:
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                emails = [str(x) for x in item.get("emails") or [] if isinstance(x, str) and "@" in x]
                if not emails:
                    continue   # nobody to tell: the tick stays on (an Owner who confirms an address later is told then)
                ok = True
                for address in emails:
                    ok = bool(self._sender.send(compose(item, address, self._base, self._today()))) and ok
                if ok:
                    self._repo.done(token, tenant)
                    told += 1
            except (KeyError, ValueError):
                log.error("number stock poll: an unexpected item was skipped")
        return told


def build_stock_poll(settings: Any, rest_url: str, anon_key: str, sender: EmailSender) -> StockPoll | None:
    """None while NUMBER_RENEWAL is off or the VoiceLink login is missing."""
    if not getattr(settings, "number_renewal", False):
        return None
    user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
    password = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
    if not (user and password):
        log.warning("number stock poll off: NUMBER_RENEWAL is on but the VoiceLink login is missing")
        return None
    from app.telephony.voicelink_api import VoicelinkApi

    return StockPoll(PostgrestWaiting(rest_url, anon_key), VoicelinkApi(user, password, base_url=settings.voicelink_api_base), sender, settings.public_web_base_url)
