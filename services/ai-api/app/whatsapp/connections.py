"""Provider connections (docs/contracts/wa-providers.md): the inbound side (find a connection, authenticate its webhook) and the connect, state and disconnect steps of a workspace. Behind WA_PROVIDERS (off);
a provider has its own switch (WA_PROVIDER_360DIALOG, off).

THE RULE: the workspace of an inbound message is the CONNECTION'S, found by the random id in the address and proved by the per-connection secret. What the body says about its own account or number is only
cross-checked against the connection (the adapter refuses a body that names another one). The database then files the message under the number the connection holds, which belongs to exactly one workspace.

Credentials: the provider's API key lives only in the workspace secrets store, under a workspace-prefixed name (`sme-ws-<workspace>-conn-wa-360dialog`); the connection's secret exists only in the provider's
webhook settings (we send it there ourselves) and as a SHA-256 in the database. Neither is ever returned, logged or put in an error."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from typing import Any

from app.connector_vault import ConnectorVault, tail
from app.outbound_http import GuardedHttp
from app.tenancy.repository import TokenRejected
from app.whatsapp.channel import Connection
from app.whatsapp.dialog360 import KEY_KIND, Dialog360Adapter, basic_header, hash_secret, new_secret
from app.whatsapp.ingest import TokenSource
from app.whatsapp.registry import ProviderOff, ProviderRegistry
from app.whatsapp.repository import WhatsAppRepository, WhatsAppStateError
from app.whatsapp.webhook import Event
from app.workspace_secrets import SecretStoreError

logger = logging.getLogger("app.whatsapp.connections")


class Refused(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


class UnknownConnection(Exception):
    """No live connection has this id (unknown, not switched on, or taken over by another save): one answer for all of them."""


def _connection(row: Any, connection_id: uuid.UUID) -> Connection | None:
    if not isinstance(row, dict):
        return None
    try:
        return Connection(
            connection_id,
            uuid.UUID(str(row["tenant_id"])),
            str(row["provider"]),
            str(row["waba_id"]),
            str(row["phone_number_id"]),
            str(row["display_phone"]) if row.get("display_phone") else None,
            str(row.get("secret_hash") or ""),
        )
    except (KeyError, ValueError):
        return None


class ConnectionService:
    def __init__(
        self,
        repository: WhatsAppRepository,
        session: TokenSource | None,
        registry: ProviderRegistry,
        *,
        vault: ConnectorVault | None = None,
        public_base_url: str | None = None,
        http: GuardedHttp | None = None,
    ) -> None:
        self._repository, self._session, self._registry = repository, session, registry
        self._vault, self._public, self._http = vault, (public_base_url or "").rstrip("/"), http

    # ------------------------------------------------------------------ inbound
    def find(self, connection_id: uuid.UUID) -> Connection | None:
        """The connection behind an address, from the database, with the channel account's own token (the receiver owns no workspace and reads no table)."""
        if self._session is None:
            return None
        try:
            row = self._repository.connection_for(self._session.token(), connection_id)
        except TokenRejected:
            self._session.invalidate()
            row = self._repository.connection_for(self._session.token(), connection_id)
        return _connection(row, connection_id)

    def receive(self, connection_id: uuid.UUID, headers: Mapping[str, str], body: bytes) -> tuple[Connection, list[Event]]:
        """The authenticated events of a webhook body. Raises UnknownConnection (no such live connection, or its provider is off) or WebhookRefused (not authentic, wrong account, malformed). The adapter authenticates
        BEFORE anything is read from the body, and the events carry only the number the connection holds."""
        connection = self.find(connection_id)
        if connection is None:
            raise UnknownConnection
        try:
            channel = self._registry.for_connection(connection)
        except ProviderOff:
            raise UnknownConnection from None
        return connection, channel.verify_webhook(headers, body)

    # ------------------------------------------------------------------ a workspace's own connection
    def state(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        row = self._repository.connection_get(token, tenant_id)
        if not row.get("configured"):
            return {"configured": False, "providers": self._registry.providers()}
        key = self._vault.get(tenant_id, KEY_KIND) if self._vault is not None else None
        return {**{k: v for k, v in row.items() if k != "connection_id"}, "key_last4": (key or {}).get("last4") or None, "key_available": bool(key and key.get("api_key"))}

    def _adapter(self, connection: Connection, key: str) -> Dialog360Adapter:
        return Dialog360Adapter(connection, api_key=lambda: key, http=self._http)

    def connect_360dialog(self, token: str, tenant_id: uuid.UUID, *, api_key: str, waba_id: str, phone_number_id: str, display_phone: str | None, coexistence: bool) -> dict[str, Any]:
        """Check the key with 360dialog (it must belong to the account the owner named: nothing is taken on a typed word), bind the connection for this workspace, keep the key in the workspace secrets store, and ask
        360dialog to send this connection's events to its own address with its own secret. The Owner switches the number on afterwards with the existing activate step."""
        if not self._registry.has("360dialog") or self._vault is None or not self._public.startswith("https://"):
            raise Refused("provider_not_available")
        probe = self._adapter(Connection(uuid.UUID(int=0), tenant_id, "360dialog", waba_id, phone_number_id, display_phone), api_key)
        access = probe.check_access()
        if not access.ok:
            if access.reason == "credentials_rejected":
                raise Refused("provider_credentials_rejected", 422)
            raise Refused("provider_rate_limited" if access.reason == "rate_limited" else "provider_unavailable", 429 if access.reason == "rate_limited" else 503)
        if access.account_ref != waba_id:
            raise Refused("provider_credentials_rejected", 422)   # the key belongs to another account (or 360dialog did not say whose: fail closed)
        if access.numbers is None or phone_number_id not in access.numbers:
            raise Refused("provider_credentials_rejected", 422)   # the typed number id must be one the key's account holds, so nobody can claim an id that is not theirs (fail closed; [unverified] that the list holds ids)
        secret = new_secret()
        try:
            bound = self._repository.connection_bind(
                token,
                tenant_id,
                {"p_provider": "360dialog", "p_waba_id": waba_id, "p_phone_number_id": phone_number_id, "p_display_phone": display_phone, "p_coexistence": coexistence, "p_secret_hash": hash_secret(secret)},
            )
        except WhatsAppStateError:
            raise Refused("wa_connection_exists") from None
        try:
            self._vault.put(tenant_id, KEY_KIND, {"api_key": api_key, "last4": tail(api_key)})
        except (SecretStoreError, ValueError):
            raise Refused("provider_unavailable", 503) from None
        connection_id = uuid.UUID(str(bound["connection_id"]))
        real = Connection(connection_id, tenant_id, "360dialog", waba_id, phone_number_id, display_phone)
        registered = self._adapter(real, api_key).register_webhook(f"{self._public}/v1/webhooks/wa/{connection_id}", basic_header(connection_id, secret))
        if not registered:
            logger.warning("wa connection: the provider did not take the webhook address")
        return {"provider": "360dialog", "status": bound.get("status"), "webhook_registered": registered, "key_last4": tail(api_key) or None, "waba_id": waba_id, "phone_number_id": phone_number_id, "display_phone": bound.get("display_phone")}

    def disconnect(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """Stop: the number is switched off first (nothing is received or sent), then the stored key is removed. The provider's own webhook setting is theirs to clear; our address answers 404 from now on."""
        row = self._repository.connection_get(token, tenant_id)
        if not row.get("configured"):
            raise Refused("provider_not_connected")
        self._repository.account_set_status(token, tenant_id, "disabled")
        if self._vault is not None:
            self._vault.delete(tenant_id, KEY_KIND)
        return {"connected": False}

