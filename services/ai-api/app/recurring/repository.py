"""Recurring reminders behind an interface (Supabase PostgREST today). Every call carries the CALLER's token; every function is a SECURITY DEFINER function of migration 20261231997911 that proves the role first
(Owner and Admin create, pause, resume and delete; Owner, Admin and Sales read). A model never reads the table."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.packs.errors import ModuleOffError
from app.recurring.errors import ReminderNotReadyError, ReminderStateError
from app.rpc_base import RpcClient


class RecurringRepository(Protocol):
    def save(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def get(self, token: str, tenant_id: uuid.UUID, reminder_id: uuid.UUID) -> dict[str, Any]: ...
    def list_reminders(self, token: str, tenant_id: uuid.UUID, status: str | None, limit: int, after: tuple[datetime, uuid.UUID] | None) -> list[dict[str, Any]]: ...
    def set_state(self, token: str, tenant_id: uuid.UUID, reminder_id: uuid.UUID, action: str) -> dict[str, Any]: ...


class PostgrestRecurringRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"SM701": ModuleOffError, "SM801": ReminderStateError, "SM803": ReminderNotReadyError}, client=client)

    def close(self) -> None:
        self._rpc.close()

    def save(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(token, "recurring_reminder_save", args)

    def get(self, token: str, tenant_id: uuid.UUID, reminder_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "recurring_reminder_get", {"p_tenant_id": str(tenant_id), "p_reminder_id": str(reminder_id)})

    def list_reminders(self, token: str, tenant_id: uuid.UUID, status: str | None, limit: int, after: tuple[datetime, uuid.UUID] | None) -> list[dict[str, Any]]:
        return self._rpc.array(
            token,
            "recurring_reminders_list",
            {
                "p_tenant_id": str(tenant_id),
                "p_status": status,
                "p_limit": limit,
                "p_after_at": after[0].isoformat() if after else None,
                "p_after_id": str(after[1]) if after else None,
            },
        )

    def set_state(self, token: str, tenant_id: uuid.UUID, reminder_id: uuid.UUID, action: str) -> dict[str, Any]:
        return self._rpc.object(token, "recurring_reminder_set_state", {"p_tenant_id": str(tenant_id), "p_reminder_id": str(reminder_id), "p_action": action})
