"""The stored WhatsApp provider connections (docs/contracts/wa-provider-connectors.md). First version: ONE JSON value per workspace and provider in the workspace secrets store (`sme-ws-<t>-conn-interakt`, `...-aisensy`), through the
connector vault: the key, the webhook secret, the AiSensy campaign names, the checklist ticks, the time of connecting. Nothing of it is returned except the last four characters of the key. No database table yet (the inbound receiver
needs one to find the workspace by its token: not built). A connection is stored, not verified: neither provider has a harmless "who am I" call in the pages read."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.connector_vault import ConnectorVault, tail
from app.wa_providers.aisensy import AiSensyClient
from app.wa_providers.errors import ProviderError
from app.wa_providers.interakt import InteraktClient

BUILT = ("interakt", "aisensy")
NOT_BUILT = ("wati", "gupshup", "other")
ALL = (*BUILT, *NOT_BUILT)
_NAME = re.compile(r"^[A-Za-z0-9 _.\-]{1,100}$")
_TEMPLATE = re.compile(r"^[a-z0-9_]{1,512}$")
_SECRET = re.compile(r"^[\x21-\x7e]{8,200}$")
CHECKLIST = {"interakt": ("provider_autoreply_off", "webhook_set"), "aisensy": ("provider_autoreply_off",)}
PLAN_NOTE = {
    "interakt": "Needs the Growth plan or above for the API; replies from your customers need the Advanced plan.",
    "aisensy": "Sending only: replies to your customers are not seen here.",
}
CAPS = {
    "interakt": {"send_template": True, "receive_messages": False, "delivery_status": False},   # the inbound receiver is not built: both stay false until it is
    "aisensy": {"send_template": True, "receive_messages": False, "delivery_status": False},
}


class Refused(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


class ProviderService:
    def __init__(self, vault: ConnectorVault | None, enabled: frozenset[str], clock: Callable[[], datetime] | None = None) -> None:
        self._vault, self._enabled = vault, enabled
        self._clock = clock or (lambda: datetime.now(UTC))

    def _need(self, provider: str) -> ConnectorVault:
        if provider not in BUILT or provider not in self._enabled or self._vault is None:
            raise Refused("provider_not_available")
        return self._vault

    def _view(self, tenant: uuid.UUID, provider: str) -> dict[str, Any]:
        built = provider in BUILT
        on = built and provider in self._enabled and self._vault is not None
        stored = self._vault.get(tenant, provider) if on and self._vault is not None else None
        done = (stored or {}).get("checklist") if isinstance((stored or {}).get("checklist"), dict) else {}
        return {
            "provider": provider,
            "webhook_url": None,   # Interakt: the address to paste; NULL until the inbound receiver exists
            "available": bool(on),
            "status": "needs_attention" if stored and stored.get("needs_attention") else ("connected" if stored else "not_connected"),
            "key_last4": str(stored.get("last4") or "") or None if stored else None,
            "connected_at": stored.get("connected_at") if stored else None,
            "capabilities": CAPS.get(provider, {"send_template": False, "receive_messages": False, "delivery_status": False}),
            "plan_note": PLAN_NOTE.get(provider),
            "checklist": [{"id": c, "done": bool(done.get(c))} for c in CHECKLIST.get(provider, ())],  # type: ignore[union-attr]
        }

    def all(self, tenant: uuid.UUID) -> list[dict[str, Any]]:
        return [self._view(tenant, p) for p in ALL]

    def put(self, tenant: uuid.UUID, provider: str, api_key: str, webhook_secret: str | None, campaigns: list[dict[str, str]] | None) -> dict[str, Any]:
        vault = self._need(provider)
        try:
            (InteraktClient if provider == "interakt" else AiSensyClient)(api_key)   # only the shape of the key is checked: no call is made
        except ProviderError:
            raise Refused("provider_credentials_rejected", 422) from None
        if webhook_secret is not None and (provider != "interakt" or not _SECRET.match(webhook_secret)):
            raise Refused("provider_credentials_rejected", 422)
        if campaigns is not None:
            if provider != "aisensy" or len(campaigns) > 20 or any(not _TEMPLATE.match(c.get("template", "")) or not _NAME.match(c.get("campaign_name", "")) for c in campaigns):
                raise Refused("provider_credentials_rejected", 422)
        before = vault.get(tenant, provider) or {}
        value = {
            "api_key": api_key,
            "last4": tail(api_key),
            "webhook_secret": webhook_secret if webhook_secret is not None else before.get("webhook_secret"),
            "campaigns": campaigns if campaigns is not None else before.get("campaigns", []),
            "checklist": before.get("checklist", {}),
            "connected_at": self._clock().isoformat(),
        }
        vault.put(tenant, provider, {k: v for k, v in value.items() if v is not None})
        return self._view(tenant, provider)

    def delete(self, tenant: uuid.UUID, provider: str) -> None:
        self._need(provider).delete(tenant, provider)

    def tick(self, tenant: uuid.UUID, provider: str, item: str, done: bool) -> dict[str, Any]:
        vault = self._need(provider)
        stored = vault.get(tenant, provider)
        if stored is None:
            raise Refused("provider_not_connected")
        if item not in CHECKLIST[provider]:
            raise Refused("invalid_checklist_item", 422)
        raw = stored.get("checklist")
        checklist: dict[str, Any] = raw if isinstance(raw, dict) else {}
        vault.put(tenant, provider, {**stored, "checklist": {**checklist, item: bool(done)}})
        return self._view(tenant, provider)
