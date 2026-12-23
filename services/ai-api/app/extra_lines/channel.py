"""Buying and giving back ONE channel (one more call at once) at the phone company, behind a port (26 Nov 2026; EXTRA_LINES). The workspace's entitlement is the database's (`extra_line_buy` charged the wallet and
recorded it); this port only makes the phone company's side true. Two providers:

  FakeChannels       buys nothing and calls nobody: staging and every test. It can be told to refuse, to prove the money goes back.
  VoicelinkChannels  the VoiceLink adapter, a SKELETON behind VOICELINK_CHANNEL_BUY (default OFF). It does the read-only checks the number buyer does (the wallet floor) and then stops at `not_built`: VoiceLink's channel
                     purchase is not in the API text we hold, so no endpoint is invented here. Nothing in a test or a run ever reaches a real purchase.

Every refusal is a closed word (`ChannelRefused.reason`); no price, id or account detail is put in a message or a log line."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.telephony.voicelink_api import ClientProfile, VoicelinkApi, VoicelinkError

log = logging.getLogger("app.extra_lines.channel")


class ChannelRefused(Exception):
    """The channel could not be bought or given back. `reason`: switch_off, no_account, wallet_low, vendor_unavailable, client_mismatch, no_free_channel, not_confirmed, busy_now, not_built."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ChannelOrder:
    ref: str   # the phone company's order word, an opaque token (letters, digits and _ . : -, at most 60)


class ChannelProvider(Protocol):
    live: bool   # True only for a provider that really buys: when False the team is told to buy the channel by hand

    def buy(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, token: str) -> ChannelOrder: ...
    def release(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, ref: str | None, token: str) -> None: ...


@dataclass
class FakeChannels:
    live: bool = False
    refuse: str | None = None   # a test sets a reason to make every purchase fail
    bought: list[uuid.UUID] = field(default_factory=list)
    released: list[uuid.UUID] = field(default_factory=list)

    def buy(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, token: str) -> ChannelOrder:
        if self.refuse:
            raise ChannelRefused(self.refuse)
        if line_id not in self.bought:   # the same line twice is the same channel
            self.bought.append(line_id)
        return ChannelOrder(ref=f"fake-{line_id.hex[:16]}")

    def release(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, ref: str | None, token: str) -> None:
        if line_id not in self.released:
            self.released.append(line_id)


class VoicelinkChannels:
    """VoiceLink (VOICELINK_CHANNEL_BUY, default OFF; EXTRA_LINES off). A shop's channels are its business client's `channel_count`: every number mapped to the client shares
    them (no channel is tied to one number). Buying an extra line raises that count by one, giving it back lowers it again. Every step READS the client first and compares, so a
    change made by hand in VoiceLink's portal is respected, and nothing is written from a guess:

      1. the switch is on                                                        -> switch_off
      2. the shop has its own VoiceLink client (our table)                      -> no_account
      3. our VoiceLink wallet is above the floor (read-only)                    -> wallet_low
      4. the client as VoiceLink lists it holds the shop's numbers and ONLY them  -> client_mismatch (never write to a client another shop shares, or to the wrong one)
      5. how many channels the shop should hold (the database: 1 + its extra lines) and how many calls it has now
      buy:     already at or above the target (a retry, or raised by hand) -> done; a free channel in our pool -> set the target, read back, it must show the target
               (else not_confirmed); no free channel -> no_free_channel (the line waits; the stock job buys channels for the pool, at most N a day)
      release: never below the target, and never below the calls going on now (busy_now: the next pass tries again); at or below already -> done.
    Never sent to VoiceLink: wallet_balance, password, phone, wallet_bypass, the plan and the rates. Every refusal is a closed word; no name, number or id is logged."""

    live = True

    def __init__(self, api: VoicelinkApi, *, enabled: bool, client_for: Callable[[str, uuid.UUID], int | None], target_for: Callable[[str, uuid.UUID], dict[str, Any]] | None = None,
                 wallet_floor_inr: float = 1000.0) -> None:
        self._api, self._enabled, self._client_for, self._target_for, self._floor = api, enabled, client_for, target_for, wallet_floor_inr

    def _profile(self, token: str, tenant_id: uuid.UUID) -> tuple[ClientProfile, dict[str, Any]]:
        if not self._enabled:
            raise ChannelRefused("switch_off")
        client_id = self._client_for(token, tenant_id)
        if client_id is None or self._target_for is None:
            raise ChannelRefused("no_account")
        target = self._target_for(token, tenant_id)
        try:
            profile = self._api.client_profile(client_id)
        except VoicelinkError as exc:
            log.warning("channel vendor_failed reason=%s", exc.reason)
            raise ChannelRefused("client_mismatch" if exc.reason in ("no_client", "profile_incomplete") else "vendor_unavailable") from None
        ours = {n[-10:] for n in (target.get("numbers") or []) if isinstance(n, str) and len(n) >= 10}
        held = {n[-10:] for n in profile.numbers if len(n) >= 10}
        if not ours or not held or not held <= ours or not (held & ours):
            log.warning("channel client_mismatch held=%d ours=%d", len(held), len(ours))
            raise ChannelRefused("client_mismatch")
        return profile, target

    def _set(self, profile: ClientProfile, count: int) -> None:
        try:
            self._api.set_client_channels(profile, count)
            after = self._api.client_profile(profile.client_id)
        except VoicelinkError as exc:
            log.warning("channel vendor_failed reason=%s", exc.reason)
            raise ChannelRefused("no_free_channel" if exc.reason == "no_channel" else "vendor_unavailable") from None
        if after.channels != count:
            log.warning("channel not_confirmed wanted=%d shown=%d", count, after.channels)
            raise ChannelRefused("not_confirmed")

    def buy(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, token: str) -> ChannelOrder:
        profile, target = self._profile(token, tenant_id)
        want = int(target.get("target") or 1)
        if profile.channels >= want:
            return ChannelOrder(ref=f"vl-ch{profile.channels}")   # a retry after a write that went through, or raised by hand: nothing to do
        try:
            if self._api.wallet().balance < self._floor:
                raise ChannelRefused("wallet_low")
            free = self._api.free_channels()
        except VoicelinkError as exc:
            log.warning("channel vendor_failed reason=%s", exc.reason)
            raise ChannelRefused("vendor_unavailable") from None
        if free is None or free < want - profile.channels:
            raise ChannelRefused("no_free_channel")
        self._set(profile, want)
        return ChannelOrder(ref=f"vl-ch{want}")

    def release(self, *, tenant_id: uuid.UUID, line_id: uuid.UUID, ref: str | None, token: str) -> None:
        profile, target = self._profile(token, tenant_id)
        want = max(1, int(target.get("target") or 1))
        if profile.channels <= want:
            return   # already given back (or lowered by hand)
        floor = max(want, int(target.get("live") or 0))
        if floor >= profile.channels:
            raise ChannelRefused("busy_now")   # the calls going on now need them: the next pass tries again
        self._set(profile, floor)
        if floor > want:
            raise ChannelRefused("busy_now")   # lowered as far as the live calls allow; the rest on the next pass
