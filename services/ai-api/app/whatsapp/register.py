"""The step after Meta's sign-up window that makes a new number work: registering it for the Cloud API (Meta: "Onboarding business customers as a Tech Provider", step 3). Without it the account looks
connected and no message arrives or leaves.

Meta asks for a six-digit PIN, which becomes the number's two-step verification PIN and is asked for again whenever the number is registered again. We choose it, one per workspace, and keep it only in the
workspace's own secret (`sme-ws-<workspace>-conn-whatsapp-pin`). It is written BEFORE Meta is asked, so a lost answer never leaves a number behind a PIN nobody knows. It is never logged, returned or put in
an error."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import secrets
import uuid
from typing import Any

from app.connector_vault import ConnectorVault
from app.errors import ApiError
from app.whatsapp.graph import GraphClient
from app.workspace_secrets import SecretStoreError

logger = logging.getLogger("app.whatsapp")

PIN_KIND = "whatsapp_pin"
_PIN = re.compile(r"[0-9]{6}")
PIN_UNKNOWN = 133005   # the number already has a two-step PIN, and it is not ours
NOT_VERIFIED = 133006   # the sign-up window was not finished for this number
WAIT = (133008, 133009, 133015, 133016)   # too many tries, or the number was removed from WhatsApp a moment ago


def already_registered(phone: dict[str, Any]) -> bool:
    """Meta says the number is live on the Cloud API: asking again could only fail on a PIN we do not hold."""
    return phone.get("status") == "CONNECTED" and phone.get("platform_type") == "CLOUD_API"


def _pin_for(vault: ConnectorVault, tenant_id: uuid.UUID) -> str:
    kept = vault.read(tenant_id, PIN_KIND)
    pin = kept.get("pin") if kept else None
    if isinstance(pin, str) and _PIN.fullmatch(pin):
        return pin
    pin = f"{secrets.randbelow(1_000_000):06d}"
    vault.put(tenant_id, PIN_KIND, {"pin": pin})
    return pin


def register_number(graph: GraphClient, vault: ConnectorVault | None, tenant_id: uuid.UUID, phone_number_id: str, token: str) -> None:
    """Returns when the number is registered; anything else is an ApiError with a reason the owner can act on."""
    if vault is None:
        raise ApiError(503, "whatsapp_unavailable", "WhatsApp is not available on this system.")
    try:
        pin = _pin_for(vault, tenant_id)
    except SecretStoreError:
        logger.error("whatsapp: the number was not registered, its PIN could not be kept")
        raise ApiError(503, "whatsapp_unavailable", "WhatsApp is not available on this system.") from None
    result = graph.register_phone(phone_number_id, token, pin)
    if result.ok and result.body.get("success") in (True, "true"):
        return
    logger.warning("whatsapp: Meta did not register the number: http=%s code=%s", result.status, result.error_code or "-")
    if result.error_code == PIN_UNKNOWN:
        raise ApiError(409, "whatsapp_number_pin", "This number already has a two-step verification PIN. Turn two-step verification off for it in WhatsApp Manager, then connect again.")
    if result.error_code == NOT_VERIFIED:
        raise ApiError(409, "whatsapp_no_access", "That number is not confirmed yet. Finish the sign-up in Meta's window and try again.")
    if result.error_code in WAIT:
        raise ApiError(409, "whatsapp_number_wait", "WhatsApp is not taking this number right now. Wait a while before you connect it again.")
    raise ApiError(502, "whatsapp_connect_refused", "WhatsApp did not accept the connection. Try again in a minute.")
