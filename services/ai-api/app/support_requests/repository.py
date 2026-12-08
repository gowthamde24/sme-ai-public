"""The two database functions of migration 20261231997830 behind an interface. Both carry the PERSON's token (Owner or Admin of the workspace, checked by the database)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient


class SupportRequestsRepository(Protocol):
    def create(self, token: str, tenant_id: uuid.UUID, tool: str, note: str | None) -> dict[str, Any]: ...
    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...


class PostgrestSupportRequestsRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, client=client)

    def create(self, token: str, tenant_id: uuid.UUID, tool: str, note: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "support_request_create", {"p_tenant_id": str(tenant_id), "p_tool": tool, "p_note": note})

    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._rpc.array(token, "support_requests_list", {"p_tenant_id": str(tenant_id)})
