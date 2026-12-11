"""The provider registry: the adapter for a connection is picked by the connection's `provider` word, and only for a provider whose own switch is on (`WA_PROVIDER_360DIALOG`; Meta's route is the existing
one and needs none). No other code branches on a provider name; a provider is added by registering one factory here. An unknown or switched-off provider is `ProviderOff`, never a fallback to another provider."""

from __future__ import annotations

from collections.abc import Callable

from app.connector_vault import ConnectorVault
from app.outbound_http import GuardedHttp
from app.whatsapp.channel import Connection, WaChannel
from app.whatsapp.dialog360 import KEY_KIND, Dialog360Adapter

Factory = Callable[[Connection], WaChannel]


class ProviderOff(Exception):
    """The provider is unknown, or its switch is off."""


class ProviderRegistry:
    def __init__(self, factories: dict[str, Factory] | None = None) -> None:
        self._factories: dict[str, Factory] = dict(factories or {})

    def register(self, provider: str, factory: Factory) -> None:
        self._factories[provider] = factory

    def providers(self) -> tuple[str, ...]:
        return tuple(self._factories)

    def has(self, provider: str) -> bool:
        return provider in self._factories

    def for_connection(self, connection: Connection) -> WaChannel:
        factory = self._factories.get(connection.provider)
        if factory is None:
            raise ProviderOff(connection.provider)
        return factory(connection)


def build_registry(enabled: frozenset[str], *, vault: ConnectorVault | None = None, http: GuardedHttp | None = None, meta: Factory | None = None) -> ProviderRegistry:
    """The registry for a system: `enabled` names the providers whose switch is on. 360dialog's key is read from the workspace secrets store, by the connection's own workspace, only when a call needs it."""
    registry = ProviderRegistry()
    if "360dialog" in enabled:
        def dialog360(connection: Connection) -> WaChannel:
            def key() -> str | None:
                stored = vault.get(connection.tenant_id, KEY_KIND) if vault is not None else None
                value = stored.get("api_key") if stored else None
                return value if isinstance(value, str) else None

            return Dialog360Adapter(connection, api_key=key, http=http)

        registry.register("360dialog", dialog360)
    if meta is not None:
        registry.register("meta", meta)
    return registry
