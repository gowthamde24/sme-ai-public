"""Routing a bought number to OUR bot, by itself and safely to repeat (18 Dec 2026).

VoiceLink only routes a number to a bot that belongs to the client the number is assigned to. A business has its own client (KYC_PER_CLIENT), so it needs its own bot, with the same addresses as our shared bot. This module makes sure of
that in three read-then-write steps, so a retry (the customer's, the worker's, or both at once) never makes a second bot or a second routing:

  1. the bot: the client's bot list is read first; a bot named "Stack19 <client id>" is used, repaired if its address or state is stale (the secret in the address was changed, or it was switched off), and made only when missing
  2. the routing: one record per number; read first; an existing record is pointed at the bot (never a second one)
  3. the answer is a closed stage and, for a refusal, a closed word; no number, id, name or address is ever logged

The addresses carry our secret token: they are built by a supplier the caller gives (never stored, never logged)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from app.telephony.voicelink_api import VoicelinkApi, VoicelinkError

log = logging.getLogger("app.numbers.routing")
Stage = Literal["bought", "mapped", "routed"]


@dataclass(frozen=True)
class BotAddress:
    """The two addresses of our bot as VoiceLink must be given them (both hold the secret token)."""

    websocket_url: str
    webhook_url: str


class RoutingRefused(Exception):
    """A closed word: `bot_failed`, `routing_failed`, `vendor_unavailable`."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def bot_name(client_id: int) -> str:
    return f"Stack19 {int(client_id)}"


def _same_address(have: object, want: str) -> bool:
    """The same address, compared by host and path (the path carries the token; nothing is printed). A missing or different one needs an update."""
    if not isinstance(have, str) or not have:
        return False
    a, b = urlsplit(have), urlsplit(want)
    return (a.scheme, a.netloc, a.path) == (b.scheme, b.netloc, b.path)


def _int(value: object) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def ensure_bot(api: VoicelinkApi, client_id: int, address: BotAddress) -> int:
    """The bot of this client: found (and repaired if stale) or created. Returns its id."""
    name = bot_name(client_id)
    try:
        for row in api.websocket_bots(client_id=client_id):
            if str(row.get("bot_name") or "") != name or _int(row.get("client_id")) not in (None, int(client_id)):
                continue
            bot_id = _int(row.get("id"))
            if bot_id is None:
                continue
            active = _int(row.get("status")) == 1
            if not active or not _same_address(row.get("websocket_url"), address.websocket_url) or not _same_address(row.get("webhook_url"), address.webhook_url):
                api.update_websocket_bot(bot_id, bot_name=name, websocket_url=address.websocket_url, webhook_url=address.webhook_url)
                log.info("number_routing bot=updated")
            else:
                log.info("number_routing bot=found")
            return bot_id
        bot_id = api.create_websocket_bot(client_id=client_id, bot_name=name, websocket_url=address.websocket_url, webhook_url=address.webhook_url)
        log.info("number_routing bot=created")
        return bot_id
    except VoicelinkError as exc:
        log.warning("number_routing refused=%s", "vendor_unavailable" if exc.reason in ("unreachable", "server", "auth") else "bot_failed")
        raise RoutingRefused("vendor_unavailable" if exc.reason in ("unreachable", "server", "auth") else "bot_failed") from None


def ensure_routing(api: VoicelinkApi, did_id: int, bot_id: int) -> None:
    """One routing record per number: read first; an existing one is pointed at the bot both ways and switched on, a missing one is created."""
    try:
        existing = next((r for r in api.call_routings() if _int(r.get("did_id")) == int(did_id)), None)
        if existing is None:
            api.create_routing(did_id=did_id, bot_id=bot_id)
            log.info("number_routing routing=created")
            return
        right = (_int(existing.get("status")) == 1 and _int(existing.get("for_inbound_call")) == 3 and _int(existing.get("for_outbound_call")) == 3
                 and _int(existing.get("inbound_websocket_bot_id")) == int(bot_id) and _int(existing.get("outbound_websocket_bot_id")) == int(bot_id))
        if right:
            log.info("number_routing routing=found")
            return
        routing_id = _int(existing.get("id"))
        if routing_id is None:
            raise RoutingRefused("routing_failed")
        api.update_routing(routing_id, bot_id=bot_id)
        log.info("number_routing routing=updated")
    except VoicelinkError as exc:
        log.warning("number_routing refused=%s", "vendor_unavailable" if exc.reason in ("unreachable", "server", "auth") else "routing_failed")
        raise RoutingRefused("vendor_unavailable" if exc.reason in ("unreachable", "server", "auth") else "routing_failed") from None


def ensure_routed(api: VoicelinkApi, *, client_id: int, did_id: int, shared_client_id: int | None, shared_bot_id: int, address_for: Callable[[], BotAddress] | None) -> None:
    """The bot for this client, then the routing. Our own client keeps the shared bot; a business client gets its own (needs the address supplier, else the shared bot is tried, which VoiceLink refuses for a business client)."""
    if shared_client_id is not None and int(client_id) == int(shared_client_id):
        ensure_routing(api, did_id, shared_bot_id)
        return
    if address_for is None:
        ensure_routing(api, did_id, shared_bot_id)
        return
    ensure_routing(api, did_id, ensure_bot(api, client_id, address_for()))


__all__ = ["BotAddress", "RoutingRefused", "bot_name", "ensure_bot", "ensure_routed", "ensure_routing"]
