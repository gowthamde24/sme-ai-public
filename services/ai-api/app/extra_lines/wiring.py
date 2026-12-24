"""Builds the extra-lines service from the deployment's settings (EXTRA_LINES, off), the same way in the API and in the worker (review of #1736, 23 Dec 2026):

  VOICELINK_CHANNEL_BUY on   the VoiceLink adapter; without the VoiceLink login the process REFUSES TO START (never a silent fake).
  VOICELINK_CHANNEL_BUY off  the fake provider (writes nothing) outside production; in production the process REFUSES TO START.
The API only checks (read only) and charges; the worker is the one writer (migration 20261231998780). The shop's client comes from the database (no Owner-only read)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from app.config import Settings
from app.extra_lines.channel import ChannelProvider, FakeChannels, VoicelinkChannels
from app.extra_lines.service import (
    ExtraLinesService,
    LineRoom,
    PoolOrders,
    PostgrestLinesRepository,
)
from app.telephony.voicelink_api import VoicelinkApi

log = logging.getLogger("app.extra_lines.wiring")


class ChannelSetupError(RuntimeError):
    """EXTRA_LINES is on but a paid line could not really get a channel: the process does not start."""


def line_room(settings: Settings) -> LineRoom:
    """The phone server's calls at once for all businesses, minus the reserve kept for the included lines."""
    return LineRoom(most=max(0, max(1, int(settings.telephony_max_concurrent)) - settings.extra_lines_reserve), warn_at=settings.extra_lines_warn_at)


def pool_orders(settings: Settings) -> PoolOrders:
    """What the worker may still order for our pool. Its settings must be the same in the API (VOICELINK_CHANNEL_SUPPLY, _BUY, _MIN_FREE, _BUYS_PER_DAY, _MONTHLY_MAX); without them no time is promised."""
    if not (settings.voicelink_channel_supply and settings.voicelink_channel_buy and settings.voicelink_channel_min_free > 0):
        return PoolOrders()
    return PoolOrders(per_day=settings.voicelink_channel_buys_per_day, channels_a_month=settings.voicelink_channel_monthly_max)


def build_extra_lines(settings: Settings, rest_url: str, anon_key: str, business_kyc: Any = None, phone: Any = None, alert: Callable[[str], None] | None = None,
                      server_token: Callable[[], str] | None = None, from_request: bool = True) -> ExtraLinesService | None:
    """`business_kyc` is no longer read (the target gives the client); kept so the API's call does not change."""
    if not settings.extra_lines:
        return None
    production = not settings.is_development and settings.admin_environment == "production"
    repo = PostgrestLinesRepository(rest_url, anon_key, server_token=server_token, from_request=from_request)
    store = getattr(phone, "store", None)
    tell = getattr(store, "telephony_alert", None)
    told = alert if alert is not None else ((lambda detail: tell(False, detail)) if tell is not None else None)
    channels: ChannelProvider
    if settings.voicelink_channel_buy:
        user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
        password = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
        if not (user and password):
            raise ChannelSetupError("EXTRA_LINES and VOICELINK_CHANNEL_BUY are on but the VoiceLink login is missing: refusing to start")
        channels = VoicelinkChannels(VoicelinkApi(user, password, base_url=settings.voicelink_api_base), repo, enabled=True, wallet_floor_inr=float(settings.picker_wallet_floor_inr))
    elif production:
        raise ChannelSetupError("EXTRA_LINES is on in production without VOICELINK_CHANNEL_BUY: a paid line would get no channel; refusing to start")
    else:
        channels = FakeChannels(store=repo)   # staging: lines are settled as if VoiceLink showed them
    limits = getattr(store, "workspace_lines", None)
    return ExtraLinesService(repo, channels, alert=told, forget=limits.forget if limits is not None else None, is_production=production,
                             room=line_room(settings), mail=getattr(getattr(phone, "capacity", None), "notice", None), orders=pool_orders(settings))


def build_extra_lines_pass(settings: Settings, rest_url: str, anon_key: str) -> Callable[[str], int] | None:
    """The worker's monthly pass (renew what is due, give grace, pause, end; retry a channel that was paid for; give a channel back). None while EXTRA_LINES is off. A team message uses the pass's own account."""
    from app.rpc_base import RpcClient

    rpc = RpcClient(rest_url, anon_key)
    current = {"token": ""}

    def tell(detail: str) -> None:
        rpc.call(current["token"], "ops_telephony_setting_report", {"p_ok": False, "p_detail": detail[:480]})

    service = build_extra_lines(settings, rest_url, anon_key, alert=tell, from_request=False)   # the worker's own scheduler token reports and locks
    if service is None:   # EXTRA_LINES off: a line still being added when the switch went off still gets its money back after 15 minutes
        from app.extra_lines.channel import _expire_all
        from app.extra_lines.service import PostgrestLinesRepository

        repo = PostgrestLinesRepository(rest_url, anon_key)
        quiet = {"told": False}

        def expire_only(token: str) -> int:
            try:
                return _expire_all(repo, token)   # nothing to refund: one cheap call, no log line
            except Exception as exc:  # noqa: BLE001 - before 998780 is applied the function does not exist: say so once per process, never fail the tick
                if not quiet["told"]:
                    quiet["told"] = True
                    log.info("extra_lines expire_unavailable %s", exc.__class__.__name__)
                return 0

        return expire_only

    def run(token: str) -> int:
        current["token"] = token
        return service.renew(token)

    return run
