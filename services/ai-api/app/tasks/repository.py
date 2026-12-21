"""Tasks behind an interface (Supabase PostgREST today; job DR B1). Every call carries the CALLER's token; the functions are those of migration 20261207090000. Failures are classified by SQLSTATE only; data-layer text is never returned or logged."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.crm.repository import RealDataGateError
from app.rpc_base import RpcClient
from app.tasks.errors import NotForSchoolsError, PlanChangedError, TaskStateError


class TasksRepository(Protocol):
    def save(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def get(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> dict[str, Any]: ...
    def list_tasks(self, token: str, tenant_id: uuid.UUID, status: str | None, limit: int, before: datetime | None) -> list[dict[str, Any]]: ...
    def contacts(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, status: str | None, limit: int, after_seq: int | None) -> list[dict[str, Any]]: ...
    def report(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> dict[str, Any]: ...
    def context(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def exclude(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_ids: list[uuid.UUID], excluded: bool) -> dict[str, Any]: ...
    def approve(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, plan_sha256: str, cap_paise: int | None) -> dict[str, Any]: ...
    def set_cap(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, cap_paise: int) -> dict[str, Any]: ...
    def set_state(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, action: str) -> dict[str, Any]: ...
    def claim(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, limit: int) -> dict[str, Any]: ...
    def result(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, row_id: uuid.UUID, result: dict[str, Any]) -> dict[str, Any]: ...
    def call_limit(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def call_facts(self, token: str, tenant_id: uuid.UUID, lead_ids: list[uuid.UUID]) -> dict[str, dict[str, Any]]: ...
    def call_limit_set(self, token: str, tenant_id: uuid.UUID, limit: int) -> dict[str, Any]: ...
    def pause_daily_limit(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> dict[str, Any]: ...
    def record_consent(self, token: str, args: dict[str, Any]) -> None: ...
    def mark_conversation(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> None: ...
    def person_save(self, token: str, tenant_id: uuid.UUID, name: str, phone: str) -> dict[str, Any]: ...
    def my_phone(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def ask_first(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def mark_asked(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_ids: list[uuid.UUID]) -> int: ...
    def ask_first_dismiss(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> None: ...


class PostgrestTasksRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"SM951": NotForSchoolsError, "SM952": PlanChangedError, "SM953": TaskStateError, "SM401": RealDataGateError}, client=client)

    def close(self) -> None:
        self._rpc.close()

    def save(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(token, "task_save", args)

    def context(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "task_context", {"p_tenant_id": str(tenant_id)})

    def get(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "task_get", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id)})

    def list_tasks(self, token: str, tenant_id: uuid.UUID, status: str | None, limit: int, before: datetime | None) -> list[dict[str, Any]]:
        return self._rpc.array(token, "tasks_list", {"p_tenant_id": str(tenant_id), "p_status": status, "p_limit": limit, "p_before": before.isoformat() if before else None})

    def contacts(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, status: str | None, limit: int, after_seq: int | None) -> list[dict[str, Any]]:
        return self._rpc.array(token, "task_contacts_list", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_status": status, "p_limit": limit, "p_after_seq": after_seq})

    def report(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "task_report", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id)})

    def exclude(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_ids: list[uuid.UUID], excluded: bool) -> dict[str, Any]:
        return self._rpc.object(token, "task_exclude", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_contact_ids": [str(c) for c in contact_ids], "p_excluded": excluded})

    def approve(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, plan_sha256: str, cap_paise: int | None) -> dict[str, Any]:
        return self._rpc.object(token, "task_approve", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_plan_sha256": plan_sha256, "p_cap_paise": cap_paise})

    def set_cap(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, cap_paise: int) -> dict[str, Any]:
        return self._rpc.object(token, "task_set_cap", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_cap_paise": cap_paise})

    def set_state(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, action: str) -> dict[str, Any]:
        return self._rpc.object(token, "task_set_state", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_action": action})

    def call_facts(self, token: str, tenant_id: uuid.UUID, lead_ids: list[uuid.UUID]) -> dict[str, dict[str, Any]]:
        """The gate's own facts of each person (task_call_facts), by lead id."""
        rows = self._rpc.array(token, "task_call_facts", {"p_tenant_id": str(tenant_id), "p_lead_ids": [str(x) for x in lead_ids]})
        return {str(r["lead_id"]): dict(r["facts"]) for r in rows}

    def claim(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "task_claim", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_limit": limit})

    def result(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, row_id: uuid.UUID, result: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(token, "task_contact_result", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_row_id": str(row_id), "p_result": result})

    def call_limit(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "task_call_limit", {"p_tenant_id": str(tenant_id)})

    def call_limit_set(self, token: str, tenant_id: uuid.UUID, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "task_call_limit_set", {"p_tenant_id": str(tenant_id), "p_limit": limit})

    def pause_daily_limit(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "task_pause_daily_limit", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id)})

    def record_consent(self, token: str, args: dict[str, Any]) -> None:
        """The existing consent ledger function (migration t003): one person, one channel; granting needs a basis and evidence."""
        self._rpc.call(token, "record_consent", args)

    def mark_conversation(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> None:
        """A plan made for a conversation: it lives in that conversation's card and is never a Needs-you item (migration 20261231770000)."""
        self._rpc.call(token, "task_mark_conversation", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id)})

    def person_save(self, token: str, tenant_id: uuid.UUID, name: str, phone: str) -> dict[str, Any]:
        """One person the Owner named and gave the number of (migration 20261231820000): saved as a contact with its lead, an existing number merged."""
        return self._rpc.object(token, "task_person_save", {"p_tenant_id": str(tenant_id), "p_name": name, "p_phone": phone})

    def my_phone(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The caller's OWN name and number from their workspace profile (migration 20261231880000), or nulls: \"send me\" and \"my number\" use it and never ask."""
        return self._rpc.object(token, "task_my_phone", {"p_tenant_id": str(tenant_id)})

    def ask_first(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "task_ask_first", {"p_tenant_id": str(tenant_id)})

    def mark_asked(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_ids: list[uuid.UUID]) -> int:
        return int(self._rpc.call(token, "task_mark_asked", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_contact_ids": [str(c) for c in contact_ids]}) or 0)

    def ask_first_dismiss(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> None:
        self._rpc.call(token, "task_ask_first_dismiss", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id)})
