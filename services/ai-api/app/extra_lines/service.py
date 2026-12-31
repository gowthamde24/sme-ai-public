"""Extra lines (26 Nov 2026; switch EXTRA_LINES, off): what an Owner may do about "calls at once", joined in the right order. The rules and the money are the database's (migration 20261231992500: the
cap, the Owner-only check, the wallet charge, the monthly renewal and its grace days); this module only carries them, buys the channel at the phone company through the port, and says every refusal as a closed word.

  add     the shop's VoiceLink client is checked first (read only: a clear "not possible" charges nothing), THEN the wallet is charged and the line recorded as 'checking'
          (one database call). The worker makes it true at VoiceLink; it works once a read shows it, or its money goes back after 15 minutes. The API never writes to VoiceLink.
          Before the charge the database also refuses when one more line would pass what the phone server can carry (`server_full`, migration 20261231998815): this module only
          keeps that number true (LineRoom), the database counts and decides.
  cancel  the line works to the end of the paid month; `keep` takes the cancel back. A cancel while 'checking' ends it and refunds it at once (the database).
  renew   the worker's pass: renew what is due, give grace, pause, end; then the one-writer pass over the VoiceLink clients, and once a day the comparison.

A price, an id or an account detail is never put in a log line."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, cast

from app.extra_lines.channel import ChannelProvider, ChannelRefused
from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

log = logging.getLogger("app.extra_lines")


class LinesBlocked(RepositoryError):
    """The line cannot be added or changed now. `reason` is a closed word: paused, at_limit, no_number, not_enough_credits, server_full, lines_coming, lines_later, not_found, unavailable, not_added."""

    reason = "unavailable"

    def __init__(self, reason: str | None = None) -> None:
        super().__init__(reason or self.reason)
        if reason and type(self) is LinesBlocked:   # the classes below keep their own word: RpcClient hands them the SQL code ("SM955"), which is no word for the screen
            self.reason = reason


class _Paused(LinesBlocked):
    reason = "paused"


class _AtLimit(LinesBlocked):
    reason = "at_limit"


class _NoNumber(LinesBlocked):
    reason = "no_number"


class _NotEnough(LinesBlocked):
    reason = "not_enough_credits"


class _ServerFull(LinesBlocked):
    reason = "server_full"


class _NotFound(LinesBlocked):
    reason = "not_found"


@dataclass(frozen=True)
class LineRoom:
    """How many extra lines all shops together may buy (TELEPHONY_MAX_CONCURRENT minus EXTRA_LINES_RESERVE; the included lines are not counted), and from how many sold the team is told."""

    most: int
    warn_at: int


@dataclass(frozen=True)
class PoolOrders:
    """How many orders a day and channels a month the worker may buy for our own pool (0 = none: the pool is not filled by itself)."""

    per_day: int = 0
    channels_a_month: int = 0

    def still_possible(self, said: dict[str, Any]) -> bool:
        """`said`: the counts the database gave (extra_lines_room). An unknown count is not possible: a time is promised only when an order can really come."""
        today, month = said.get("orders_today"), said.get("channels_month")
        return isinstance(today, int) and isinstance(month, int) and today < self.per_day and month < self.channels_a_month


class LinesRepository(Protocol):
    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]: ...
    def by_key(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any] | None: ...
    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool) -> dict[str, Any]: ...
    def renew(self, token: str, limit: int) -> dict[str, Any]: ...


class RenewNowRepository(Protocol):
    """(number renewal part 4b) a repository that can take a line's month now (the PostgREST one; older fakes need not)."""

    def renew_now(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestLinesRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None, server_token: Callable[[], str] | None = None, from_request: bool = False) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"SM954": _Paused, "SM955": _AtLimit, "SM956": _NoNumber, "SM957": _NotEnough, "SM958": _NotFound, "SM959": _ServerFull}, client=client)
        self._server_token = server_token
        self._from_request = from_request   # True in the API, where the caller's token is a person's; the worker passes its own scheduler token

    def can_report(self) -> bool:
        """May this process tell the database how a channel purchase ended? The database takes that from a server identity only (the billing account, or the worker's scheduler account)."""
        return not self._from_request or self._server_token is not None

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "extra_lines_get", {"p_tenant_id": str(tenant_id)})

    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        return self._rpc.object(token, "extra_line_buy", {"p_tenant_id": str(tenant_id), "p_key": key})

    def by_key(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any] | None:
        got = self._rpc.call(token, "extra_line_by_key", {"p_tenant_id": str(tenant_id), "p_key": key})
        return got if isinstance(got, dict) else None

    def room(self, token: str, room: LineRoom, refused: bool = False) -> dict[str, Any]:
        """Keep the most lines that may be sold true in the database (a server identity only) and hear how many are sold; `told`: the team has a new alert."""
        return self._rpc.object(self._server(token), "extra_lines_room", {"p_max": room.most, "p_warn": room.warn_at, "p_refused": refused})

    def channel_result(self, token: str, line_id: uuid.UUID, ok: bool, ref: str | None) -> dict[str, Any]:
        if self._server_token is not None:
            token = self._server_token()
        return self._rpc.object(token, "extra_line_channel_result", {"p_id": str(line_id), "p_ok": ok, "p_ref": ref})

    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool) -> dict[str, Any]:
        return self._rpc.object(token, "extra_line_cancel", {"p_tenant_id": str(tenant_id), "p_id": str(line_id), "p_cancel": cancel})

    def renew_now(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "extra_line_renew_now", {"p_tenant_id": str(tenant_id), "p_id": str(line_id)})

    def renew(self, token: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "extra_lines_renew", {"p_limit": limit})

    # ---------------------------------------------------------------------------------------------------------------------------- the channel store (migration 20261231998780)
    def _server(self, token: str) -> str:
        return self._server_token() if self._server_token is not None else token

    def channel_target(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(self._server(token), "extra_lines_channel_target", {"p_tenant_id": str(tenant_id)})

    def expire(self, token: str) -> int:
        got = self._rpc.call(token, "extra_channel_expire", {})
        return got if isinstance(got, int) else 0

    def slot_take(self, token: str, name: str, holder: uuid.UUID, seconds: int) -> bool:
        return self._rpc.call(token, "extra_channel_slot_take", {"p_name": name, "p_holder": str(holder), "p_seconds": seconds}) is True

    def slot_done(self, token: str, name: str, holder: uuid.UUID) -> None:
        self._rpc.call(token, "extra_channel_slot_done", {"p_name": name, "p_holder": str(holder)})

    def clients(self, token: str) -> list[dict[str, Any]]:
        rows = self._rpc.call(token, "extra_channel_clients", {})
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def observe(self, token: str, tenant_id: uuid.UUID, seen: int, written: bool) -> dict[str, Any]:
        return self._rpc.object(token, "extra_channel_observe", {"p_tenant_id": str(tenant_id), "p_seen": seen, "p_written": written})

    def trying(self, token: str, tenant_id: uuid.UUID, count: int) -> bool:
        return self._rpc.call(token, "extra_channel_trying", {"p_tenant_id": str(tenant_id), "p_count": count}) is True

    def refuse_newest(self, token: str, tenant_id: uuid.UUID) -> int:
        got = self._rpc.call(token, "extra_channel_refuse_newest", {"p_tenant_id": str(tenant_id)})
        return got if isinstance(got, int) else 0

    def touch(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.call(token, "extra_channel_touch", {"p_tenant_id": str(tenant_id)})

    def hold(self, token: str, tenant_id: uuid.UUID, word: str | None) -> None:
        self._rpc.call(token, "extra_channel_hold", {"p_tenant_id": str(tenant_id), "p_hold": word})

    def report(self, token: str, tenant_id: uuid.UUID, word: str, detail: str) -> None:
        self._rpc.call(token, "ops_extra_channel_report", {"p_tenant_id": str(tenant_id), "p_word": word, "p_detail": detail[:480]})


class ExtraLinesService:
    def __init__(self, repo: LinesRepository, channels: ChannelProvider, *, alert: Callable[[str], None] | None = None, forget: Callable[[uuid.UUID], None] | None = None,
                 is_production: bool = False, room: LineRoom | None = None, mail: Callable[[str, str], None] | None = None,
                 orders: PoolOrders | None = None) -> None:
        self._repo, self._channels, self._alert, self._forget = repo, channels, alert, forget   # forget: the call gate's memory of the workspace's lines (a change applies at once on this instance)
        self._room, self._mail = room, mail   # mail: an e-mail to us (subject, text) when many lines are sold or one was refused for want of room
        self._orders = orders or PoolOrders()   # the pool's own limits: whether "about 15 minutes" can be true
        self._tell_by_hand = is_production and not channels.live   # never in production (wiring refuses to start), kept as a second fence

    def overview(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.get(token, tenant_id)

    def add(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        earlier = self._repo.by_key(token, tenant_id, key)   # a repeated press (a lost answer) gets the line it already made: never checked or charged again
        if earlier is not None:
            if earlier.get("channel_state") == "failed":   # that press ended without a channel (refunded): never shown as a success; its own word, so the screen drops the key
                raise LinesBlocked("not_added")
            return earlier
        if not getattr(self._repo, "can_report", lambda: True)():
            raise LinesBlocked("unavailable")   # no server identity to read the shop's client with: nothing is charged
        try:
            self._channels.precheck(tenant_id=tenant_id, token=token)   # read only; a clear "not possible" charges nothing
        except ChannelRefused as refused:
            log.info("extra_line not_possible reason=%s", refused.reason)
            raise LinesBlocked(self._pool_word(token) if refused.reason == "no_free_channel" else "unavailable") from None
        if self._room is not None:
            try:
                self._room_said(token, self._room)   # the number the database decides with, before every purchase; unwritten = nothing is sold
            except Exception as exc:  # noqa: BLE001 - nothing was charged
                log.warning("extra_line room_unwritten %s", exc.__class__.__name__)
                raise LinesBlocked("unavailable") from None
        try:
            row = self._repo.buy(token, tenant_id, key)   # every rule and the wallet charge, atomically; the line starts 'checking'
        except LinesBlocked as blocked:
            if blocked.reason == "server_full":
                self._room_after(token, True)
            raise
        self._room_after(token, False)
        if self._tell_by_hand:
            self._tell("Extra lines: a line was bought and paid, but no channel is written at the phone company (the fake provider). Raise the client by hand in the VoiceLink portal.")
        self._changed(tenant_id)
        return row

    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool = True) -> dict[str, Any]:
        row = self._repo.cancel(token, tenant_id, line_id, cancel)
        self._changed(tenant_id)
        return row

    def renew_now(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID) -> dict[str, Any]:
        """Takes the line's month now from the credits (the database decides: grace or paused works again, an early month, or nothing when paid well ahead)."""
        row = cast(RenewNowRepository, self._repo).renew_now(token, tenant_id, line_id)
        self._changed(tenant_id)   # a paused line resuming changes the channels the shop should have
        return row

    def renew(self, token: str, limit: int = 50) -> int:
        """The worker's pass: the money (renew, grace, pause, end), then the one-writer pass and the daily comparison. Returns how many lines it renewed, paused or ended."""
        total = 0
        try:
            out = self._repo.renew(token, limit)
            total = sum(int(out.get(k) or 0) for k in ("renewed", "grace", "paused", "ended"))
            if total:
                log.info("extra_lines renewals renewed=%s grace=%s paused=%s ended=%s", out.get("renewed"), out.get("grace"), out.get("paused"), out.get("ended"))
        except Exception as exc:  # noqa: BLE001 - the channels below still run
            log.warning("extra_lines renew_failed %s", exc.__class__.__name__)
        for step in (self._channels.run, self._channels.daily):
            try:
                step(token)
            except Exception as exc:  # noqa: BLE001 - one step never stops the other
                log.warning("extra_lines channel_step_failed %s", exc.__class__.__name__)
        return total

    def _changed(self, tenant_id: uuid.UUID) -> None:
        if self._forget is not None:
            self._forget(tenant_id)

    def _pool_word(self, token: str) -> str:
        """Our pool is empty. `lines_coming` (about 15 minutes: its next slot) only while the worker may still order today and this month, else `lines_later` (no time is named)."""
        if self._room is None:
            return "lines_later"
        try:
            said = self._room_said(token, self._room)
        except Exception as exc:  # noqa: BLE001 - nothing was charged; without the counts no time is promised
            log.warning("extra_line orders_unknown %s", exc.__class__.__name__)
            return "lines_later"
        return "lines_coming" if self._orders.still_possible(said) else "lines_later"

    def _room_said(self, token: str, room: LineRoom, refused: bool = False) -> dict[str, Any]:
        """Keeps the number true and hears how many are sold. The database keeps one open alert of each kind (many sold; one refused for want of room); the e-mail goes with a new one. Counts only, never a shop."""
        got: dict[str, Any] = self._repo.room(token, room, refused)   # type: ignore[attr-defined]
        if got.get("told") is not True:
            return got
        sold = int(got.get("sold") or 0)
        log.warning("extra_lines sold=%d most=%d refused=%s", sold, room.most, refused)
        if self._mail is None:
            return got
        try:
            self._mail("An extra line could not be sold: no room" if refused else f"{sold} extra lines are sold",
                       f"{sold} extra lines are sold to all businesses together; the most is {room.most}. " + ("A purchase was refused and nothing was charged. " if refused else "")
                       + "More room needs a higher TELEPHONY_MAX_CONCURRENT (and a server that carries it).")
        except Exception as exc:  # noqa: BLE001 - a failed message never stops a purchase; the staff alert is there
            log.warning("extra_lines mail_failed %s", exc.__class__.__name__)
        return got

    def _room_after(self, token: str, refused: bool) -> None:
        if self._room is not None:
            try:
                self._room_said(token, self._room, refused)
            except Exception as exc:  # noqa: BLE001 - only the class is logged; a failed message never changes the answer
                log.warning("extra_lines room_not_told %s", exc.__class__.__name__)

    def _tell(self, detail: str) -> None:
        if self._alert is not None:
            try:
                self._alert(detail)
            except Exception as exc:  # noqa: BLE001 - only the class is logged; a failed alert never spoils the answer
                log.warning("extra_lines alert_failed %s", exc.__class__.__name__)
