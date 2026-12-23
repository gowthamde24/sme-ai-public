# ruff: noqa: E501
"""The one read: public.phone_fact_pack with the signed-in caller's OWN token. The database decides who may read it (the workspace's Owner or Admin once migration 20261231998660 is live; before that it refuses: 42501)."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from app.rpc_base import RpcClient


class KnowsRepository(Protocol):
    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestKnowsRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "phone_fact_pack", {"p_tenant_id": str(tenant_id)})
