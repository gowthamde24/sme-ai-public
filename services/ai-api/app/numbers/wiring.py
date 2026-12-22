"""Builds the number picker's service from the deployment's settings: off unless PHONE_PICKER is on AND a VoiceLink login and our client and bot ids are given (a half-configured picker never spends money)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from app.config import Settings
from app.numbers.buyer import BuyerSettings
from app.numbers.routing import BotAddress
from app.numbers.service import NumberListing, NumberService, PostgrestNumberRepository
from app.telephony.settings import gate_settings
from app.telephony.voicelink_api import VoicelinkApi

log = logging.getLogger("app.numbers.wiring")


def bot_address_supplier(settings: Settings) -> Callable[[], BotAddress] | None:
    """Builds the two addresses of OUR bot from this API's own public address and the secret token it already holds (the same addresses deploy/voicelink-bot-url.sh prints for the portal form): nothing is pasted and
    nothing is logged. None when either is missing: then only the shared bot is tried."""
    base = (settings.public_base_url or "").strip().rstrip("/")
    token = settings.voicelink_ws_token.get_secret_value() if settings.voicelink_ws_token else ""
    if not base or len(token) < 32:
        return None
    ws = base.replace("https://", "wss://", 1).replace("http://", "ws://", 1) + f"/v1/telephony/voicelink/ws/{token}"
    hook = f"{base}/v1/telephony/voicelink/webhook/{token}"
    return lambda: BotAddress(ws, hook)


def build_number_listing(rest_url: str, anon_key: str, business_kyc: Any = None, server_token: Callable[[], str] | None = None, *, live: bool = False) -> NumberListing:
    """The read of a workspace's own numbers: always on (a database read with the member's own token), whatever the number picker's settings are. `live`: TELEPHONY_MODE=live (the gate's reading of it)."""
    return NumberListing(PostgrestNumberRepository(rest_url, anon_key, server_token=server_token, from_request=True), business_kyc, live=live)


def build_numbers(settings: Settings, rest_url: str, anon_key: str, business_kyc: Any = None, server_token: Callable[[], str] | None = None) -> NumberService | None:
    if not settings.phone_picker:
        return None
    user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
    password = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
    if not (user and password and settings.picker_client_id and settings.picker_bot_id):
        log.warning("number_picker off: PHONE_PICKER is on but the VoiceLink login, PICKER_CLIENT_ID or PICKER_BOT_ID is missing")
        return None
    api = VoicelinkApi(user, password, base_url=settings.voicelink_api_base)
    buyer = BuyerSettings(client_id=int(settings.picker_client_id), bot_id=int(settings.picker_bot_id), wallet_floor_inr=float(settings.picker_wallet_floor_inr), max_total_inr=float(settings.picker_max_total_inr), shared_client_id=int(settings.picker_client_id), address_for=bot_address_supplier(settings))
    return NumberService(PostgrestNumberRepository(rest_url, anon_key, server_token=server_token, from_request=True), api, buyer, kyc=business_kyc, live=gate_settings(settings).mode == "live")   # KYC_PER_CLIENT: the number goes to the workspace's own client


def build_number_finisher(settings: Settings, rest_url: str, anon_key: str) -> Callable[[str], Any] | None:
    """The worker's pass that finishes bought numbers (NUMBER_FINISHER). Off unless it is switched on AND the same pieces the picker needs are given (the VoiceLink login, our client and bot ids): a half-configured one does nothing."""
    from app.numbers.finisher import NumberFinisher
    from app.rpc_base import RpcClient

    if not settings.number_finisher:
        return None
    user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
    password = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
    if not (user and password and settings.picker_client_id and settings.picker_bot_id):
        log.warning("number_finisher off: NUMBER_FINISHER is on but the VoiceLink login, PICKER_CLIENT_ID or PICKER_BOT_ID is missing")
        return None
    api = VoicelinkApi(user, password, base_url=settings.voicelink_api_base)
    buyer = BuyerSettings(client_id=int(settings.picker_client_id), bot_id=int(settings.picker_bot_id), wallet_floor_inr=float(settings.picker_wallet_floor_inr), max_total_inr=float(settings.picker_max_total_inr), shared_client_id=int(settings.picker_client_id), address_for=bot_address_supplier(settings))
    finisher = NumberFinisher(api, buyer, RpcClient(rest_url, anon_key))
    return finisher.run
