"""The database's door for the categories (migration 20261231998866). The caller's token goes with every call; the database decides who may and every rule."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

REASONS = {"SM965": "name_taken", "SM966": "category_limit", "SM967": "order_changed", "SM968": "name_too_long"}


class CategoryRefused(RepositoryError):
    """`reason` is a closed word of REASONS."""

    def __init__(self, code: str = "") -> None:
        super().__init__(code)
        self.reason = REASONS.get(code, "name_taken")


class CategoryRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {code: CategoryRefused for code in REASONS})

    def all(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "sell_categories_list", {"p_tenant_id": str(tenant_id)})

    def create(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID, name: str) -> dict[str, Any]:
        return self._rpc.object(token, "sell_category_create", {"p_tenant_id": str(tenant_id), "p_id": str(category_id), "p_name": name})

    def rename(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID, name: str) -> dict[str, Any]:
        return self._rpc.object(token, "sell_category_rename", {"p_tenant_id": str(tenant_id), "p_id": str(category_id), "p_name": name})

    def order(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[str, Any]:
        return self._rpc.object(token, "sell_categories_order", {"p_tenant_id": str(tenant_id), "p_ids": [str(i) for i in ids]})

    def remove(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "sell_category_remove", {"p_tenant_id": str(tenant_id), "p_id": str(category_id)})

    def assign(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID | None, name: str | None, items: Any) -> dict[str, Any]:
        return self._rpc.object(token, "sell_category_assign", {"p_tenant_id": str(tenant_id), "p_category_id": None if category_id is None else str(category_id), "p_name": name, "p_items": items})

    def material(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "sell_category_material", {"p_tenant_id": str(tenant_id)})
