"""The three reads (migration 20261231994100). Every call carries the caller's token: the database
decides who may read (Owner, Admin, Sales)."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient


class InstantLeadsRepository(Protocol):
    def summary(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...

    def activity(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> list[Any]: ...

    def queue(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> list[Any]: ...


class PostgrestInstantLeads:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, client=client)

    def summary(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "instant_leads_summary", {"p_tenant_id": str(tenant_id)})

    def activity(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> list[Any]:
        got = self._rpc.call(
            token, "instant_leads_activity", {"p_tenant_id": str(tenant_id), **args}
        )
        return list(got or [])

    def queue(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> list[Any]:
        got = self._rpc.call(token, "instant_leads_queue", {"p_tenant_id": str(tenant_id), **args})
        return list(got or [])
