"""An extra channel (one more call at once) made true at the phone company, behind a port (26 Nov 2026; EXTRA_LINES). ONE writer, ONE number to reach (planner's design after the
second review of #1736, 23 Dec 2026; migration 20261231998780):

  precheck   the API, before any charge: the shop has a verified client, it is not held, it holds the shop's numbers and only them, and our pool has a free channel. Read only.
             A clear "not possible" refuses the purchase and nothing is charged. The purchase itself then starts 'checking' in the database.
  run        the worker, one pass at a time (the database's 'pass' slot): for each client, read it, tell the database what it showed (base saved before the first write,
             a change by hand holds the client, checking lines confirmed or refunded), and write only when the count differs from wanted, up or down (never below the
             calls going on when lowering). A lost answer, a crash, a late change and two purchases come right in a later pass.
  daily      once a day (the 'daily' slot): every client compared with what it should hold; too few AND too many reported. One bad shop never stops it.

Two providers: FakeChannels (writes nothing: staging and every test) and VoicelinkChannels (VOICELINK_CHANNEL_BUY). Every reason is a closed word; no name, number, id or
price is put in a message or a log line."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.telephony.voicelink_api import ClientProfile, VoicelinkApi, VoicelinkError

log = logging.getLogger("app.extra_lines.channel")

SLOT_SECONDS = 300   # longer than a pass can take; renewed right before each write


class ChannelRefused(Exception):
    """A purchase is clearly not possible now (nothing is charged). `reason`: switch_off, no_account, held, client_mismatch, wallet_low, no_free_channel, vendor_unavailable."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ChannelStore(Protocol):
    """The database side (PostgrestLinesRepository). `token`: the caller's; a server identity is used where the database asks for one."""

    def channel_target(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def slot_take(self, token: str, name: str, holder: uuid.UUID, seconds: int) -> bool: ...
    def slot_done(self, token: str, name: str, holder: uuid.UUID) -> None: ...
    def clients(self, token: str) -> list[dict[str, Any]]: ...
    def observe(self, token: str, tenant_id: uuid.UUID, seen: int, written: bool) -> dict[str, Any]: ...
    def trying(self, token: str, tenant_id: uuid.UUID, count: int) -> bool: ...
    def refuse_newest(self, token: str, tenant_id: uuid.UUID, count: int) -> int: ...
    def hold(self, token: str, tenant_id: uuid.UUID, word: str | None) -> None: ...
    def report(self, token: str, tenant_id: uuid.UUID, word: str, detail: str) -> None: ...


class ChannelProvider(Protocol):
    live: bool   # True only for a provider that really writes to the phone company

    def precheck(self, *, tenant_id: uuid.UUID, token: str) -> None: ...
    def run(self, token: str) -> None: ...
    def daily(self, token: str) -> None: ...


@dataclass
class FakeChannels:
    live: bool = False
    refuse: str | None = None   # a test sets a reason to make every purchase's check fail
    checked: list[uuid.UUID] = field(default_factory=list)
    runs: int = 0

    def precheck(self, *, tenant_id: uuid.UUID, token: str) -> None:
        if self.refuse:
            raise ChannelRefused(self.refuse)
        self.checked.append(tenant_id)

    def run(self, token: str) -> None:
        self.runs += 1

    def daily(self, token: str) -> None:
        return None


def _holds_ours(profile: ClientProfile, state: dict[str, Any]) -> bool:
    ours = {n[-10:] for n in (state.get("numbers") or []) if isinstance(n, str) and len(n) >= 10}
    held = {n[-10:] for n in profile.numbers if len(n) >= 10}
    return bool(ours) and bool(held) and held <= ours


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _tenant(state: dict[str, Any]) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(state.get("tenant_id")))
    except ValueError:
        return None


class VoicelinkChannels:
    """VoiceLink (VOICELINK_CHANNEL_BUY). A shop's channels are its business client's `channel_count`; every number mapped to the client shares them. Never sent: wallet_balance,
    password, phone, wallet_bypass, plan, rates."""

    live = True

    def __init__(self, api: VoicelinkApi, store: ChannelStore, *, enabled: bool, wallet_floor_inr: float = 1000.0) -> None:
        self._api, self._store, self._enabled, self._floor = api, store, enabled, wallet_floor_inr

    # ------------------------------------------------------------------------------------------------------------------------------ the API: check before a charge (read only)
    def precheck(self, *, tenant_id: uuid.UUID, token: str) -> None:
        if not self._enabled:
            raise ChannelRefused("switch_off")
        state = self._store.channel_target(token, tenant_id)
        client_id = _int(state.get("client_id"))
        if client_id is None or client_id <= 0:
            raise ChannelRefused("no_account")
        if state.get("hold"):
            raise ChannelRefused("held")
        try:
            profile = self._api.client_profile(client_id)
            if not _holds_ours(profile, state):
                raise ChannelRefused("client_mismatch")
            base, lines = _int(state.get("base")), _int(state.get("lines")) or 0
            need = 1 if base is None else (base + lines + 1) - profile.channels
            if need > 0:
                if self._api.wallet().balance < self._floor:
                    raise ChannelRefused("wallet_low")
                free = self._api.free_channels()
                if free is None or free < need:
                    raise ChannelRefused("no_free_channel")
        except VoicelinkError as exc:
            log.info("channel precheck vendor reason=%s", exc.reason)
            raise ChannelRefused("client_mismatch" if exc.reason in ("no_client", "profile_incomplete") else "vendor_unavailable") from None

    # ------------------------------------------------------------------------------------------------------------------------------ the worker: one pass, one writer
    def run(self, token: str) -> None:
        if not self._enabled:
            return
        holder = uuid.uuid4()
        if not self._store.slot_take(token, "pass", holder, SLOT_SECONDS):
            return   # another pass is running
        try:
            for state in self._store.clients(token):
                try:
                    self._one(token, state, holder)
                except Exception as exc:  # noqa: BLE001 - one bad client never stops the pass; it is read again on the next one
                    log.warning("channel client_failed %s", exc.__class__.__name__)
        finally:
            try:
                self._store.slot_done(token, "pass", holder)
            except Exception as exc:  # noqa: BLE001 - the slot lapses by itself
                log.warning("channel slot_done_failed %s", exc.__class__.__name__)

    def _one(self, token: str, state: dict[str, Any], holder: uuid.UUID) -> None:
        tenant_id, client_id = _tenant(state), _int(state.get("client_id"))
        if tenant_id is None or client_id is None:
            return
        try:
            profile = self._api.client_profile(client_id)
        except VoicelinkError as exc:
            if exc.reason not in ("no_client", "profile_incomplete"):
                log.info("channel read_failed reason=%s", exc.reason)
                return   # nothing known, nothing written: the next pass reads again
            profile = None
        if profile is None or not _holds_ours(profile, state):   # checked before base is saved and before every write
            self._store.hold(token, tenant_id, "client_mismatch")
            self._store.report(token, tenant_id, "client_mismatch", "A shop's VoiceLink client holds another shop's number, none of ours, or cannot be read in full. Nothing is written to it.")
            return
        if state.get("hold") == "client_mismatch":
            self._store.hold(token, tenant_id, None)
        seen = self._store.observe(token, tenant_id, profile.channels, False)
        if seen.get("hold"):
            if seen.get("hold") == "hand_change":
                self._store.report(token, tenant_id, "hand_change", "A shop's VoiceLink channel count was changed outside Stack19. Nothing is written until an operator rebases it (app.operator_extra_channel_rebase).")
            return
        wanted = _int(seen.get("wanted"))
        if wanted is None:
            return
        target = wanted if wanted >= profile.channels else max(wanted, _int(seen.get("live")) or 0, 1)   # lowering never below the calls going on
        if target == profile.channels:
            return
        if target > profile.channels:
            free = self._api.free_channels()
            short = (target - profile.channels) - max(free or 0, 0)
            if short > 0:
                self._store.refuse_newest(token, tenant_id, short)   # the newest checking lines get their money back now; the rest are kept
                return
        if not self._store.slot_take(token, "pass", holder, SLOT_SECONDS) or not self._store.trying(token, tenant_id, target):
            return
        try:
            self._api.set_client_channels(profile, target)
        except VoicelinkError as exc:
            log.warning("channel write_failed reason=%s", exc.reason)
            if exc.reason == "no_channel" and target > profile.channels:
                self._store.refuse_newest(token, tenant_id, target - profile.channels)
            elif exc.reason not in ("unreachable", "server") and (exc.status or 0) < 500:
                self._store.report(token, tenant_id, "vendor_refused", "VoiceLink refused a channel change for a shop. The next pass tries again; check the client if it keeps happening.")
            return   # an unknown answer: the next pass reads what VoiceLink really holds
        try:
            after = self._api.client_profile(client_id)
        except VoicelinkError:
            return
        self._compare(token, tenant_id, profile, after)
        self._store.observe(token, tenant_id, after.channels, True)

    def _compare(self, token: str, tenant_id: uuid.UUID, before: ClientProfile, after: ClientProfile) -> None:
        names = ("first_name", "last_name", "username", "email", "is_active", "negative_threshold", "numbers")
        changed = [n for n in names if getattr(before, n) != getattr(after, n)]
        changed += [k for (k, a), (_, b) in zip(before.others, after.others, strict=False) if a != b]
        if changed:   # only the count was to change: the names of the fields, never their values
            log.warning("channel other_fields_changed fields=%s", ",".join(changed))
            self._store.report(token, tenant_id, "other_fields", f"After a channel change, other fields of a shop's VoiceLink client changed too ({', '.join(changed)}). Check the client in the VoiceLink portal.")

    # ------------------------------------------------------------------------------------------------------------------------------ the daily comparison
    def daily(self, token: str) -> None:
        if not self._enabled:
            return
        holder = uuid.uuid4()
        if not self._store.slot_take(token, "daily", holder, SLOT_SECONDS):
            return   # done today, or running
        try:
            for state in self._store.clients(token):
                try:
                    tenant_id, client_id, wanted = _tenant(state), _int(state.get("client_id")), _int(state.get("wanted"))
                    if tenant_id is None or client_id is None or wanted is None:
                        continue
                    have = self._api.client_profile(client_id).channels
                    if have != wanted:
                        word = "too_few" if have < wanted else "too_many"
                        self._store.report(token, tenant_id, word, f"The daily check: a shop's VoiceLink client holds {abs(have - wanted)} channel(s) {'fewer' if have < wanted else 'more'} than it should.")
                except Exception as exc:  # noqa: BLE001 - one bad shop never stops the comparison
                    log.warning("channel daily_failed %s", exc.__class__.__name__)
        finally:
            try:
                self._store.slot_done(token, "daily", holder)
            except Exception as exc:  # noqa: BLE001
                log.warning("channel slot_done_failed %s", exc.__class__.__name__)
