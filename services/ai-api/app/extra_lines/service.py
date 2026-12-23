"""Extra lines (26 Nov 2026; switch EXTRA_LINES, off): what an Owner may do about "calls at once", joined in the right order. The rules and the money are the database's (migration 20261231992500: the
cap, the Owner-only check, the wallet charge, the monthly renewal and its grace days); this module only carries them, buys the channel at the phone company through the port, and says every refusal as a closed word.

  add     the wallet is charged and the line recorded (one database call), THEN the channel is bought: done (the line counts), clearly not done (the money goes back at
          once, the shop is told it was not charged), or unknown ('checking': the worker settles it within 15 minutes). No line ever waits (planner, review of #1736, 23 Dec).
  cancel  the line works to the end of the paid month; `keep` takes the cancel back. A cancel while 'checking' gives the money back.
  renew   the worker's pass: renew what is due, give grace, pause, end; buy a channel the API did not get to; settle 'checking' lines; give back the channel of an ended
          line (only one we added); once a day compare the shops with VoiceLink. One bad row never stops the pass.

A price, an id or an account detail is never put in a log line."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from typing import Any, Protocol

from app.extra_lines.channel import ChannelOrder, ChannelProvider, ChannelRefused, ChannelUnknown
from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

log = logging.getLogger("app.extra_lines")


class LinesBlocked(RepositoryError):
    """The line cannot be added or changed now. `reason` is a closed word: paused, at_limit, no_number, not_enough_credits, not_found, unavailable."""

    reason = "unavailable"

    def __init__(self, reason: str | None = None) -> None:
        super().__init__(reason or self.reason)
        if reason:
            self.reason = reason


class _Paused(LinesBlocked):
    reason = "paused"


class _AtLimit(LinesBlocked):
    reason = "at_limit"


class _NoNumber(LinesBlocked):
    reason = "no_number"


class _NotEnough(LinesBlocked):
    reason = "not_enough_credits"


class _NotFound(LinesBlocked):
    reason = "not_found"


class LinesRepository(Protocol):
    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]: ...
    def channel_result(self, token: str, line_id: uuid.UUID, ok: bool, ref: str | None) -> dict[str, Any]: ...
    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool) -> dict[str, Any]: ...
    def renew(self, token: str, limit: int) -> dict[str, Any]: ...
    def released(self, token: str, line_id: uuid.UUID) -> None: ...
    def checking(self, token: str, line_id: uuid.UUID, ref: str | None) -> dict[str, Any]: ...
    def shops(self, token: str) -> list[uuid.UUID]: ...


class PostgrestLinesRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None, server_token: Callable[[], str] | None = None, from_request: bool = False) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"SM954": _Paused, "SM955": _AtLimit, "SM956": _NoNumber, "SM957": _NotEnough, "SM958": _NotFound}, client=client)
        self._server_token = server_token
        self._from_request = from_request   # True in the API, where the caller's token is a person's; the worker passes its own scheduler token

    def can_report(self) -> bool:
        """May this process tell the database how a channel purchase ended? The database takes that from a server identity only (the billing account, or the worker's scheduler account)."""
        return not self._from_request or self._server_token is not None

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "extra_lines_get", {"p_tenant_id": str(tenant_id)})

    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        return self._rpc.object(token, "extra_line_buy", {"p_tenant_id": str(tenant_id), "p_key": key})

    def channel_result(self, token: str, line_id: uuid.UUID, ok: bool, ref: str | None) -> dict[str, Any]:
        if self._server_token is not None:
            token = self._server_token()
        return self._rpc.object(token, "extra_line_channel_result", {"p_id": str(line_id), "p_ok": ok, "p_ref": ref})

    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool) -> dict[str, Any]:
        return self._rpc.object(token, "extra_line_cancel", {"p_tenant_id": str(tenant_id), "p_id": str(line_id), "p_cancel": cancel})

    def renew(self, token: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "extra_lines_renew", {"p_limit": limit})

    def released(self, token: str, line_id: uuid.UUID) -> None:
        self._rpc.call(token, "extra_line_released", {"p_id": str(line_id)})

    def _server(self, token: str) -> str:
        return self._server_token() if self._server_token is not None else token

    def channel_target(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """{target, client_id, live, numbers}: the channels the shop's client should hold, its verified client, its calls now, its VoiceLink numbers (migration 20261231998780)."""
        return self._rpc.object(self._server(token), "extra_lines_channel_target", {"p_tenant_id": str(tenant_id)})

    def lease(self, token: str, tenant_id: uuid.UUID, holder: uuid.UUID) -> bool:
        return self._rpc.call(self._server(token), "extra_lines_channel_lease", {"p_tenant_id": str(tenant_id), "p_holder": str(holder), "p_seconds": 60}) is True

    def unlease(self, token: str, tenant_id: uuid.UUID, holder: uuid.UUID) -> None:
        self._rpc.call(self._server(token), "extra_lines_channel_unlease", {"p_tenant_id": str(tenant_id), "p_holder": str(holder)})

    def checking(self, token: str, line_id: uuid.UUID, ref: str | None) -> dict[str, Any]:
        return self._rpc.object(self._server(token), "extra_line_channel_checking", {"p_id": str(line_id), "p_ref": ref})

    def shops(self, token: str) -> list[uuid.UUID]:
        out: list[uuid.UUID] = []
        for raw in self._rpc.call(token, "extra_lines_channel_shops", {}) or []:
            try:
                out.append(uuid.UUID(str(raw)))
            except ValueError:
                continue
        return out


def _rows(rows: Any) -> list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]]:
    out: list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]] = []
    for row in rows if isinstance(rows, list) else []:
        try:
            out.append((uuid.UUID(str(row["id"])), uuid.UUID(str(row["tenant_id"])), row))
        except (KeyError, TypeError, ValueError):
            continue
    return out


QUIET = frozenset({"busy_now", "locked", "vendor_unavailable"})   # a give-back that comes right on a later pass by itself
DAY = 24 * 3600.0


def _settled_ref(order: ChannelOrder, tried: str | None) -> str:
    """A line that was 'checking' after a raise to N whose answer was unknown, found at N or more: the raise was ours (vl-add), so its give-back takes one channel down."""
    if tried and tried.startswith("vl-try-ch") and order.ref.startswith("vl-had-ch") and int(order.ref[9:]) >= int(tried[9:]):
        return "vl-add-ch" + order.ref[9:]
    return order.ref


class ExtraLinesService:
    def __init__(self, repo: LinesRepository, channels: ChannelProvider, *, alert: Callable[[str], None] | None = None, forget: Callable[[uuid.UUID], None] | None = None,
                 is_production: bool = False, clock: Callable[[], float] = time.monotonic) -> None:
        self._repo, self._channels, self._alert, self._forget = repo, channels, alert, forget   # forget: the call gate's memory of the workspace's lines (a change applies at once on this instance)
        self._tell_by_hand = is_production and not channels.live   # never in production (wiring refuses to start), kept as a second fence
        self._told: set[uuid.UUID] = set()   # the ended lines the team was told about (once each, not on every pass)
        self._clock = clock
        self._compared_at: float | None = None   # the daily comparison with VoiceLink

    def overview(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.get(token, tenant_id)

    def add(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        row = self._repo.buy(token, tenant_id, key)   # every rule and the wallet charge, atomically, or a closed refusal
        if row.get("channel_state") == "pending" and getattr(self._repo, "can_report", lambda: True)():   # else it stays pending: the worker buys the channel and reports it
            row = self._buy_channel(token, tenant_id, uuid.UUID(str(row["id"])), None, row)
            if row.get("channel_state") == "failed":
                self._changed(tenant_id)
                raise LinesBlocked("unavailable")
        self._changed(tenant_id)
        return row

    def _buy_channel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, tried: str | None, row: dict[str, Any]) -> dict[str, Any]:
        """Done (bought), clearly not done (failed, refunded), or unknown (checking). Returns the line as the database now has it."""
        try:
            order = self._channels.buy(tenant_id=tenant_id, line_id=line_id, token=token)
        except ChannelUnknown as unknown:
            log.info("extra_line channel_checking reason=%s", unknown.reason)
            return self._repo.checking(token, line_id, unknown.ref or tried)
        except ChannelRefused as refused:
            log.warning("extra_line channel_not_bought reason=%s", refused.reason)
            done = self._repo.channel_result(token, line_id, False, None)   # the first month goes back whole, the line never counted
            self._tell(f"Extra lines: a shop could not get a channel ({refused.reason}); it was not charged.")
            return done
        done = self._repo.channel_result(token, line_id, True, _settled_ref(order, tried))
        if self._tell_by_hand:
            self._tell("Extra lines: a line was bought and paid, but no channel was bought at the phone company. Buy one by hand in the VoiceLink portal.")
        return done

    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool = True) -> dict[str, Any]:
        row = self._repo.cancel(token, tenant_id, line_id, cancel)
        self._changed(tenant_id)
        return row

    def renew(self, token: str, limit: int = 50) -> int:
        """The worker's pass. Returns how many lines it renewed, paused or ended (for the log)."""
        out = self._repo.renew(token, limit)
        for line_id, tenant_id, row in _rows(out.get("pending")):   # paid, but the API stopped before the channel was bought
            self._safely(self._settle_pending, token, line_id, tenant_id, row)
        for line_id, tenant_id, row in _rows(out.get("checking")):
            self._safely(self._settle_checking, token, line_id, tenant_id, row)
        for line_id, tenant_id, row in _rows(out.get("release")):
            self._safely(self._give_back, token, line_id, tenant_id, row)
        self._safely(self._compare_daily, token, None, None, {})
        total = sum(int(out.get(k) or 0) for k in ("renewed", "grace", "paused", "ended"))
        if total:
            log.info("extra_lines renewals renewed=%s grace=%s paused=%s ended=%s", out.get("renewed"), out.get("grace"), out.get("paused"), out.get("ended"))
        return total

    def _safely(self, step: Callable[[str, Any, Any, dict[str, Any]], None], token: str, line_id: Any, tenant_id: Any, row: dict[str, Any]) -> None:
        try:
            step(token, line_id, tenant_id, row)
        except Exception as exc:  # noqa: BLE001 - one bad row never stops the pass; it is tried again on the next one
            log.warning("extra_lines step_failed step=%s %s", getattr(step, "__name__", "step"), exc.__class__.__name__)

    def _settle_pending(self, token: str, line_id: uuid.UUID, tenant_id: uuid.UUID, row: dict[str, Any]) -> None:
        self._buy_channel(token, tenant_id, line_id, None, row)
        self._changed(tenant_id)

    def _settle_checking(self, token: str, line_id: uuid.UUID, tenant_id: uuid.UUID, row: dict[str, Any]) -> None:
        tried = row.get("ref") if isinstance(row.get("ref"), str) else None
        if row.get("cancelled") or row.get("expired"):   # 15 minutes without an answer, or cancelled meanwhile: the money goes back and the raise is put back
            self._repo.channel_result(token, line_id, False, None)
            try:
                self._channels.release(tenant_id=tenant_id, line_id=line_id, ref=tried, token=token)
            except ChannelRefused as refused:
                self._tell(f"Extra lines: a line was refunded after its channel answer stayed unknown, and the channel could not be put back ({refused.reason}). Check the client in the VoiceLink portal.")
            self._changed(tenant_id)
            return
        self._buy_channel(token, tenant_id, line_id, tried, row)
        self._changed(tenant_id)

    def _give_back(self, token: str, line_id: uuid.UUID, tenant_id: uuid.UUID, row: dict[str, Any]) -> None:
        ref = row.get("ref") if isinstance(row.get("ref"), str) else None
        try:
            self._channels.release(tenant_id=tenant_id, line_id=line_id, ref=ref, token=token)
        except ChannelRefused as refused:
            if refused.reason not in QUIET and line_id not in self._told and len(self._told) < 1000:
                self._told.add(line_id)
                self._tell(f"Extra lines: a line ended and its channel could not be given back ({refused.reason}); give it back by hand in the VoiceLink portal.")
            return
        self._repo.released(token, line_id)

    def _compare_daily(self, token: str, _line: Any, _tenant: Any, _row: dict[str, Any]) -> None:
        now = self._clock()
        if self._compared_at is not None and now - self._compared_at < DAY:
            return
        self._compared_at = now
        words: dict[str, int] = {}
        for tenant_id in self._repo.shops(token):
            word = self._channels.compare(tenant_id=tenant_id, token=token)
            if word:
                words[word] = words.get(word, 0) + 1
        if words:
            self._tell("Extra lines: the daily check with VoiceLink found differences: " + ", ".join(f"{k} {v}" for k, v in sorted(words.items())) + ". Check those shops' clients in the VoiceLink portal.")

    def _changed(self, tenant_id: uuid.UUID) -> None:
        if self._forget is not None:
            self._forget(tenant_id)

    def _tell(self, detail: str) -> None:
        if self._alert is not None:
            try:
                self._alert(detail)
            except Exception as exc:  # noqa: BLE001 - only the class is logged; a failed alert never spoils the answer
                log.warning("extra_lines alert_failed %s", exc.__class__.__name__)
