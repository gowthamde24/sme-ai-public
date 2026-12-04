"""The browser voice's daily numbers in the database (job DV follow-up, migration 20261213090000): `browser_voice_usage_get` / `_add`, called with the member's own token. Numbers only."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from app.rpc_base import RpcClient


class UsageStore(Protocol):
    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def add(self, token: str, tenant_id: uuid.UUID, seconds: int, chars: int, sessions: int) -> dict[str, Any]: ...
    def month(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestUsageStore:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "browser_voice_usage_get", {"p_tenant_id": str(tenant_id)})

    def add(self, token: str, tenant_id: uuid.UUID, seconds: int, chars: int, sessions: int) -> dict[str, Any]:
        return self._rpc.object(token, "browser_voice_usage_add", {"p_tenant_id": str(tenant_id), "p_seconds": seconds, "p_chars": chars, "p_sessions": sessions})

    def month(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The month so far, {month_start, seconds, days_counted} (migration 20261231997000; read only). Without that migration the database has no such function and this raises: the caller treats it as 'not tracked'."""
        return self._rpc.object(token, "browser_voice_usage_month", {"p_tenant_id": str(tenant_id)})
