"""Buying and giving back ONE channel (one more call at once) at the phone company, behind a port (26 Nov 2026; EXTRA_LINES). The workspace's entitlement is the database's (`extra_line_buy` charged the wallet and
recorded it); this port only makes the phone company's side true. Two providers:

  FakeChannels       buys nothing and calls nobody: staging and every test. It can be told to refuse, to prove the money goes back.
  VoicelinkChannels  VoiceLink (VOICELINK_CHANNEL_BUY): the shop's business client's channel count, raised or lowered with `Update Client` under a lock per shop.

Three outcomes (planner's decision on the review of #1736, 23 Dec 2026; no line ever waits):
  ChannelOrder     done: VoiceLink shows it. `ref` says what we did (vl-add-chN raised to N, vl-had-chN it already held N, nothing written).
  ChannelRefused   clearly not done (a refusal, no free channel, the wrong client, nothing written): the money goes back at once.
  ChannelUnknown   the write may or may not have happened (timeout, 5xx, read-back not showing it yet, or the shop's lock is held by another step): the line is 'checking'
                   and the worker settles it within 15 minutes.
Every reason is a closed word; no price, id or account detail is put in a message or a log line."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.telephony.voicelink_api import ClientProfile, VoicelinkApi, VoicelinkError

log = logging.getLogger("app.extra_lines.channel")


class ChannelRefused(Exception):
    """Clearly not done, nothing changed at VoiceLink. `reason`: switch_off, no_account, wallet_low, vendor_unavailable, vendor_refused, client_mismatch, no_free_channel,
    busy_now (give-back: calls going on), locked (give-back: another step holds the shop's lock)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ChannelUnknown(Exception):
    """The answer is unknown: a raise may have gone through. `ref` (vl-try-chN) names the count we tried, or None when nothing was written (the lock was held)."""

    def __init__(self, reason: str, ref: str | None = None) -> None:
        super().__init__(reason)
        self.reason, self.ref = reason, ref


@dataclass(frozen=True)
class ChannelOrder:
    ref: str   # the phone company's order word, an opaque token (letters, digits and _ . : -, at most 60)


class ChannelProvider(Protocol):
    live: bool   # True only for a provider that really buys: when False the team is told to buy the channel by hand

    def buy(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, token: str) -> ChannelOrder: ...
    def release(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, ref: str | None, token: str) -> None: ...
    def compare(self, *, tenant_id: uuid.UUID, token: str) -> str | None: ...


@dataclass
class FakeChannels:
    live: bool = False
    refuse: str | None = None   # a test sets a reason to make every purchase fail
    unknown: str | None = None  # a test sets a reason to make every purchase's answer unknown (the line goes 'checking')
    bought: list[uuid.UUID] = field(default_factory=list)
    released: list[uuid.UUID] = field(default_factory=list)

    def buy(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, token: str) -> ChannelOrder:
        if self.refuse:
            raise ChannelRefused(self.refuse)
        if self.unknown:
            raise ChannelUnknown(self.unknown, "vl-try-ch2")
        if line_id not in self.bought:   # the same line twice is the same channel
            self.bought.append(line_id)
        return ChannelOrder(ref=f"fake-{line_id.hex[:16]}")

    def release(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, ref: str | None, token: str) -> None:
        if line_id not in self.released:
            self.released.append(line_id)

    def compare(self, *, tenant_id: uuid.UUID, token: str) -> str | None:
        return None


class VoicelinkChannels:
    """VoiceLink (VOICELINK_CHANNEL_BUY). A shop's channels are its business client's `channel_count`; every number mapped to the client shares them. Each step:

      1. the switch is on (switch_off), the shop has a verified client (no_account; from the database's target, so the worker needs no Owner-only read)
      2. the shop's LOCK (database, shared by the API and the worker, lapses by itself): held by another step -> buy: unknown (checking, the worker retries), give-back: locked
      3. a FRESH target under the lock (1 + the lines that hold, are getting or are checking a channel) and the shop's calls now
      4. the client as VoiceLink lists it holds the shop's numbers and ONLY them (client_mismatch: never a client another shop shares, never one without the number)
      buy:      at or above the target -> done, nothing written (vl-had); our wallet floor and a free pool channel (wallet_low, no_free_channel); write the target with the client's
                own profile; read back: the count must show (else unknown) and every other field must be unchanged (else the team is told; the count stands)
      give-back: ONLY what we added (vl-add, or a vl-try whose count shows): one channel down, never below the target or the calls going on (busy_now); a client raised by
                hand keeps its extra channels; nothing to take back -> done.
    Never sent: wallet_balance, password, phone, wallet_bypass, plan, rates. No name, number or id is logged."""

    live = True

    def __init__(self, api: VoicelinkApi, *, enabled: bool, target_for: Callable[[str, uuid.UUID], dict[str, Any]], lease: Callable[[str, uuid.UUID, uuid.UUID], bool],
                 unlease: Callable[[str, uuid.UUID, uuid.UUID], None], wallet_floor_inr: float = 1000.0, drift: Callable[[str], None] | None = None) -> None:
        self._api, self._enabled, self._target_for, self._floor = api, enabled, target_for, wallet_floor_inr
        self._lease, self._unlease, self._drift = lease, unlease, drift

    # ------------------------------------------------------------------------------------------------------------------------------ the shared steps
    def _locked(self, token: str, tenant_id: uuid.UUID) -> uuid.UUID | None:
        if not self._enabled:
            raise ChannelRefused("switch_off")
        holder = uuid.uuid4()
        try:
            return holder if self._lease(token, tenant_id, holder) else None
        except Exception as exc:  # noqa: BLE001 - the database did not answer: nothing was written anywhere
            log.warning("channel lease_failed %s", exc.__class__.__name__)
            raise ChannelRefused("vendor_unavailable") from None

    def _free(self, token: str, tenant_id: uuid.UUID, holder: uuid.UUID) -> None:
        try:
            self._unlease(token, tenant_id, holder)
        except Exception as exc:  # noqa: BLE001 - the lock lapses by itself
            log.warning("channel unlease_failed %s", exc.__class__.__name__)

    def _read(self, token: str, tenant_id: uuid.UUID) -> tuple[ClientProfile, dict[str, Any]]:
        target = self._target_for(token, tenant_id)
        client_id = target.get("client_id")
        if not isinstance(client_id, int) or isinstance(client_id, bool) or client_id <= 0:
            raise ChannelRefused("no_account")
        try:
            profile = self._api.client_profile(client_id)
        except VoicelinkError as exc:
            log.warning("channel vendor_failed reason=%s", exc.reason)
            raise ChannelRefused("client_mismatch" if exc.reason in ("no_client", "profile_incomplete") else "vendor_unavailable") from None
        ours = {n[-10:] for n in (target.get("numbers") or []) if isinstance(n, str) and len(n) >= 10}
        held = {n[-10:] for n in profile.numbers if len(n) >= 10}
        if not ours or not held or not held <= ours:
            log.warning("channel client_mismatch held=%d ours=%d", len(held), len(ours))
            raise ChannelRefused("client_mismatch")
        return profile, target

    def _write(self, profile: ClientProfile, count: int) -> None:
        """Sets the count and reads it back. A clear refusal: ChannelRefused (nothing changed); an unknown answer: ChannelUnknown(vl-try-chN)."""
        tried = f"vl-try-ch{count}"
        try:
            self._api.set_client_channels(profile, count)
        except VoicelinkError as exc:
            log.warning("channel write_failed reason=%s", exc.reason)
            if exc.reason == "no_channel":
                raise ChannelRefused("no_free_channel") from None
            if exc.reason in ("unreachable", "server") or (exc.status or 0) >= 500:
                raise ChannelUnknown("vendor_unknown", tried) from None
            raise ChannelRefused("vendor_refused") from None
        try:
            after = self._api.client_profile(profile.client_id)
        except VoicelinkError as exc:
            log.warning("channel readback_failed reason=%s", exc.reason)
            raise ChannelUnknown("vendor_unknown", tried) from None
        if after.channels != count:
            log.warning("channel not_confirmed wanted=%d shown=%d", count, after.channels)
            raise ChannelUnknown("not_confirmed", tried)
        before = (profile.first_name, profile.last_name, profile.username, profile.email, profile.is_active, profile.negative_threshold, profile.numbers)
        now = (after.first_name, after.last_name, after.username, after.email, after.is_active, after.negative_threshold, after.numbers)
        if before != now:   # only the count was to change: tell the team (the names of the fields that differ, never their values)
            names = ("first_name", "last_name", "username", "email", "is_active", "negative_threshold", "numbers")
            changed = ",".join(n for n, a, b in zip(names, before, now, strict=True) if a != b)
            log.warning("channel other_fields_changed fields=%s", changed)
            if self._drift is not None:
                self._drift(f"Extra lines: after a channel change, other fields of a shop's VoiceLink client changed too ({changed}). Check the client in the VoiceLink portal.")

    # ------------------------------------------------------------------------------------------------------------------------------ buy, give back, compare
    def buy(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, token: str) -> ChannelOrder:
        holder = self._locked(token, tenant_id)
        if holder is None:
            raise ChannelUnknown("locked")   # another step is changing this shop's channels: nothing written; the worker settles the line
        try:
            profile, target = self._read(token, tenant_id)
            want = int(target.get("target") or 1)
            if profile.channels >= want:
                return ChannelOrder(ref=f"vl-had-ch{profile.channels}")
            try:
                if self._api.wallet().balance < self._floor:
                    raise ChannelRefused("wallet_low")
                free = self._api.free_channels()
            except VoicelinkError as exc:
                log.warning("channel vendor_failed reason=%s", exc.reason)
                raise ChannelRefused("vendor_unavailable") from None
            if free is None or free < want - profile.channels:
                raise ChannelRefused("no_free_channel")
            self._write(profile, want)
            return ChannelOrder(ref=f"vl-add-ch{want}")
        finally:
            self._free(token, tenant_id, holder)

    def release(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, ref: str | None, token: str) -> None:
        found = re.fullmatch(r"vl-(add|try)-ch([0-9]{1,3})", ref or "")
        if found is None:
            return   # nothing of ours to take back (vl-had: the client already held it; the fake provider; no ref)
        holder = self._locked(token, tenant_id)
        if holder is None:
            raise ChannelRefused("locked")
        try:
            profile, target = self._read(token, tenant_id)
            if found.group(1) == "try" and profile.channels < int(found.group(2)):
                return   # the raise we tried never showed: nothing to take back
            want = max(1, int(target.get("target") or 1))
            if profile.channels <= want:
                return   # already given back, or lowered by hand
            lower = max(want, int(target.get("live") or 0), profile.channels - 1)   # ONE channel: ours; never below the target or the calls going on
            if lower >= profile.channels:
                raise ChannelRefused("busy_now")
            try:
                self._write(profile, lower)
            except ChannelUnknown:
                raise ChannelRefused("vendor_unavailable") from None   # the next pass reads again and sees whether it went through
        finally:
            self._free(token, tenant_id, holder)

    def compare(self, *, tenant_id: uuid.UUID, token: str) -> str | None:
        """The daily check: the client holds at least the channels the shop pays for. A closed word when it does not (or cannot be read), None when it does. Read only."""
        try:
            profile, target = self._read(token, tenant_id)
        except ChannelRefused as refused:
            return refused.reason
        return "short" if profile.channels < int(target.get("target") or 1) else None
