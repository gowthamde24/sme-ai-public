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
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.telephony.voicelink_api import ClientProfile, VoicelinkApi, VoicelinkError

log = logging.getLogger("app.extra_lines.channel")

SLOT_SECONDS = 300   # longer than a pass can take; renewed right before each write
PASS_SECONDS = 60.0  # a pass stops after this (well below the job's 120 s); the next one starts with the shops read longest ago (the database orders them)
EXPIRE_MAX = 50      # refunds per pass (one per database call)


class ChannelRefused(Exception):
    """A purchase is clearly not possible now (nothing is charged). `reason`: switch_off, no_account, held, client_mismatch, wallet_low, no_free_channel, vendor_unavailable."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ChannelStore(Protocol):
    """The database side (PostgrestLinesRepository). `token`: the caller's; a server identity is used where the database asks for one."""

    def channel_target(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def expire(self, token: str) -> int: ...
    def slot_take(self, token: str, name: str, holder: uuid.UUID, seconds: int) -> bool: ...
    def slot_done(self, token: str, name: str, holder: uuid.UUID) -> None: ...
    def clients(self, token: str) -> list[dict[str, Any]]: ...
    def observe(self, token: str, tenant_id: uuid.UUID, seen: int, written: bool) -> dict[str, Any]: ...
    def trying(self, token: str, tenant_id: uuid.UUID, count: int) -> bool: ...
    def refuse_newest(self, token: str, tenant_id: uuid.UUID) -> int: ...
    def hold(self, token: str, tenant_id: uuid.UUID, word: str | None) -> None: ...
    def touch(self, token: str, tenant_id: uuid.UUID) -> None: ...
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
    store: ChannelStore | None = None   # staging: lines are settled as if VoiceLink showed them at once (never in production: the wiring refuses the fake there)

    def precheck(self, *, tenant_id: uuid.UUID, token: str) -> None:
        if self.refuse:
            raise ChannelRefused(self.refuse)
        self.checked.append(tenant_id)

    def run(self, token: str) -> None:
        self.runs += 1
        if self.store is None:
            return
        _expire_all(self.store, token)
        for state in self.store.clients(token):
            tenant_id, lines, checking = _tenant(state), _int(state.get("lines")) or 0, _int(state.get("checking")) or 0
            if tenant_id is None or state.get("hold"):
                continue
            if state.get("base") is None:
                state = self.store.observe(token, tenant_id, 1 + lines - checking, True)   # the shop's own channel and what it already holds: base 1
            wanted = _int(state.get("wanted"))
            if wanted is not None:
                self.store.observe(token, tenant_id, wanted, True)

    def daily(self, token: str) -> None:
        return None


def _expire_all(store: ChannelStore, token: str) -> int:
    """15 minutes without VoiceLink showing it: refunded, one line per database call."""
    done = 0
    while done < EXPIRE_MAX and store.expire(token) > 0:
        done += 1
    return done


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

    def __init__(self, api: VoicelinkApi, store: ChannelStore, *, enabled: bool, wallet_floor_inr: float = 1000.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._api, self._store, self._enabled, self._floor, self._clock = api, store, enabled, wallet_floor_inr, clock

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
                if free is None:   # the pool could not be read: not known to be empty
                    raise ChannelRefused("vendor_unavailable")
                if free < need:
                    raise ChannelRefused("no_free_channel")
        except VoicelinkError as exc:
            log.info("channel precheck vendor reason=%s", exc.reason)
            raise ChannelRefused("client_mismatch" if exc.reason in ("no_client", "profile_incomplete") else "vendor_unavailable") from None

    # ------------------------------------------------------------------------------------------------------------------------------ the worker: one pass, one writer
    def run(self, token: str) -> None:
        try:
            _expire_all(self._store, token)   # 15 minutes without VoiceLink showing it: refunded, whatever the reads below do (even with the switch off)
        except Exception as exc:  # noqa: BLE001 - tried again on the next pass
            log.warning("channel expire_failed %s", exc.__class__.__name__)
        if not self._enabled:
            return
        holder = uuid.uuid4()
        if not self._store.slot_take(token, "pass", holder, SLOT_SECONDS):
            return   # another pass is running
        try:
            states = self._store.clients(token)
            if not states:
                return
            try:
                profiles = self._api.client_profiles()   # ONE read of the client list per pass
                free = self._api.free_channels()        # None: unknown (never taken for 0)
            except VoicelinkError as exc:
                log.info("channel list_failed reason=%s", exc.reason)
                return
            if not profiles:
                log.info("channel list_empty")   # an empty list is a failed read, never "every client is gone"
                return
            deadline = self._clock() + PASS_SECONDS
            for k, state in enumerate(states):   # the database lists the shops read longest ago first: a pass that runs out of time is continued by the next
                if self._clock() > deadline:
                    log.info("channel pass_out_of_time done=%d of=%d", k, len(states))
                    return
                try:
                    free = self._one(token, state, holder, profiles, free)
                except Exception as exc:  # noqa: BLE001 - one bad client never stops the pass; it is read again on the next one
                    log.warning("channel client_failed %s", exc.__class__.__name__)
                    self._touch(token, state)
        finally:
            try:
                self._store.slot_done(token, "pass", holder)
            except Exception as exc:  # noqa: BLE001 - the slot lapses by itself
                log.warning("channel slot_done_failed %s", exc.__class__.__name__)

    def _one(self, token: str, state: dict[str, Any], holder: uuid.UUID, profiles: dict[int, ClientProfile | None], free: int | None) -> int | None:
        tenant_id, client_id = _tenant(state), _int(state.get("client_id"))
        if tenant_id is None or client_id is None:
            return free
        profile = profiles.get(client_id)
        if profile is None or not _holds_ours(profile, state):   # not listed, incomplete, or the wrong numbers: checked before base is saved and before every write
            self._store.hold(token, tenant_id, "client_mismatch")
            self._store.report(token, tenant_id, "client_mismatch", "A shop's VoiceLink client holds another shop's number, none of ours, or cannot be read in full. Nothing is written to it.")
            return free
        if state.get("hold") == "client_mismatch":
            self._store.hold(token, tenant_id, None)
        seen = self._store.observe(token, tenant_id, profile.channels, False)
        if seen.get("odd"):
            return free   # an unexpected count, seen once: read again next pass before deciding; nothing is written now
        if (_int(seen.get("short_minutes")) or 0) >= 60:   # paid, working lines the client has not held for an hour: a person must look now
            self._store.report(token, tenant_id, "too_few", "A shop's VoiceLink client has held fewer channels than its paid lines need for over an hour.")
        if (_int(seen.get("over_minutes")) or 0) >= 60:    # a lowering that never works (the time calls hold it up is not counted): our cost
            self._store.report(token, tenant_id, "too_many", "A shop's VoiceLink client has held more channels than it should for over an hour (a lowering that does not work).")
        if seen.get("hold"):
            if seen.get("hold") == "hand_change":
                self._store.report(token, tenant_id, "hand_change", "A shop's VoiceLink channel count was changed outside Stack19. Nothing is written until an operator rebases it (app.operator_extra_channel_rebase).")
            return free
        wanted = _int(seen.get("wanted"))
        if wanted is None:
            return free
        target = wanted if wanted >= profile.channels else max(wanted, _int(seen.get("live")) or 0, 1)   # lowering never below the calls going on
        if target == profile.channels:
            return free
        need = target - profile.channels
        if need > 0:
            if free is None:
                return free   # the pool is unknown: keep checking, refund nothing
            if need > free:
                self._short(token, tenant_id, need - max(free, 0))
                return free
        try:   # read again right before the write: a change made in the portal meanwhile is never overwritten
            fresh = self._api.client_profile(client_id)
        except VoicelinkError:
            return free
        if fresh != profile:
            log.info("channel changed_before_write")
            return free   # the next pass reads it and decides
        if not self._store.slot_take(token, "pass", holder, SLOT_SECONDS) or not self._store.trying(token, tenant_id, target):
            return free
        try:
            self._api.set_client_channels(profile, target)
        except VoicelinkError as exc:
            log.warning("channel write_failed reason=%s", exc.reason)
            if exc.reason in ("unreachable", "server") or (exc.status or 0) >= 500:
                return free   # an unknown answer: the next pass reads what VoiceLink really holds
            if need > 0:      # a clear refusal of a raise (no channel, or anything else): the newest lines get their money back now
                self._short(token, tenant_id, need)
            if exc.reason != "no_channel":
                self._store.report(token, tenant_id, "vendor_refused", "VoiceLink refused a channel change for a shop. The next pass tries again; check the client if it keeps happening.")
            return free
        if free is not None:
            free -= need
        try:
            after = self._api.client_profile(client_id)
        except VoicelinkError:
            return free
        self._compare(token, tenant_id, profile, after)
        self._store.observe(token, tenant_id, after.channels, True)
        return free

    def _touch(self, token: str, state: dict[str, Any]) -> None:
        """A shop whose step failed goes to the back of the next pass's order (else a broken shop would stay first)."""
        tenant_id = _tenant(state)
        if tenant_id is None:
            return
        try:
            self._store.touch(token, tenant_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("channel touch_failed %s", exc.__class__.__name__)

    def _short(self, token: str, tenant_id: uuid.UUID, short: int) -> None:
        refused = 0
        while refused < short and self._store.refuse_newest(token, tenant_id) > 0:   # the newest checking lines are refunded, one per call; the rest are kept
            refused += 1
        if refused < short:   # paid, WORKING lines are short and there is nothing left to refund: a person must add channels now
            self._store.report(token, tenant_id, "pool_empty", "A shop pays for more channels than its VoiceLink client holds, and our pool has none free. Buy channels for the pool now.")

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
            profiles = self._api.client_profiles()
            for state in self._store.clients(token):
                try:
                    tenant_id, client_id, wanted = _tenant(state), _int(state.get("client_id")), _int(state.get("wanted"))
                    if tenant_id is None or client_id is None or wanted is None or state.get("hold"):
                        continue
                    if (_int(state.get("checking")) or 0) > 0 or state.get("seen") != wanted:
                        continue   # being added or lowered right now: the pass is on it
                    profile = profiles.get(client_id)
                    if profile is None:
                        continue
                    have = profile.channels
                    if have != wanted:
                        word = "too_few" if have < wanted else "too_many"
                        self._store.report(token, tenant_id, word, f"The daily check: a shop's VoiceLink client holds {abs(have - wanted)} channel(s) {'fewer' if have < wanted else 'more'} than it should.")
                except Exception as exc:  # noqa: BLE001 - one bad shop never stops the comparison
                    log.warning("channel daily_failed %s", exc.__class__.__name__)
        except VoicelinkError as exc:
            log.info("channel daily_list_failed reason=%s", exc.reason)
        finally:
            try:
                self._store.slot_done(token, "daily", holder)
            except Exception as exc:  # noqa: BLE001
                log.warning("channel slot_done_failed %s", exc.__class__.__name__)
