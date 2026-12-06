"""The four database functions of migration 20261231997840 behind an interface (the lead pull). The people's switch carries the person's token (Owner or Admin, second factor); the worker's three carry the scheduler account's."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError


class PullNotAllowed(RepositoryError):
    """SQLSTATE 55000: asking for the 1-minute read when the operator has not allowed it, or Read now while pulling is off."""


class PullWait(RepositoryError):
    """SQLSTATE 54000: Read now pressed again within a minute."""


class CrmPullRepository(Protocol):
    def pull_set(self, token: str, tenant_id: uuid.UUID, type_: str, on: bool, back_days: int, every_min: int | None = None) -> dict[str, Any] | None: ...
    def pull_read_now(self, token: str, tenant_id: uuid.UUID, type_: str) -> dict[str, Any] | None: ...
    def pull_due(self, worker: str, limit: int) -> list[dict[str, Any]]: ...
    def pull_apply(self, worker: str, connection_id: uuid.UUID, rows: list[dict[str, Any]], cursor: datetime) -> dict[str, Any]: ...
    def pull_failed(self, worker: str, connection_id: uuid.UUID, reason: str) -> bool: ...


class PostgrestCrmPullRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"55000": PullNotAllowed, "54000": PullWait}, client=client)

    def pull_set(self, token: str, tenant_id: uuid.UUID, type_: str, on: bool, back_days: int, every_min: int | None = None) -> dict[str, Any] | None:
        args: dict[str, Any] = {"p_tenant_id": str(tenant_id), "p_type": type_, "p_on": on, "p_back_days": back_days}
        if every_min is not None:
            args["p_every_min"] = every_min
        got = self._rpc.call(token, "crm_pull_set", args)
        return got if isinstance(got, dict) else None

    def pull_read_now(self, token: str, tenant_id: uuid.UUID, type_: str) -> dict[str, Any] | None:
        got = self._rpc.call(token, "crm_pull_read_now", {"p_tenant_id": str(tenant_id), "p_type": type_})
        return got if isinstance(got, dict) else None

    def pull_due(self, worker: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(worker, "scheduler_crm_pull_due", {"p_limit": limit})

    def pull_apply(self, worker: str, connection_id: uuid.UUID, rows: list[dict[str, Any]], cursor: datetime) -> dict[str, Any]:
        return self._rpc.object(worker, "scheduler_crm_pull_apply", {"p_connection_id": str(connection_id), "p_rows": rows, "p_cursor": cursor.isoformat()})

    def pull_failed(self, worker: str, connection_id: uuid.UUID, reason: str) -> bool:
        return self._rpc.call(worker, "scheduler_crm_pull_failed", {"p_connection_id": str(connection_id), "p_reason": reason}) is True
