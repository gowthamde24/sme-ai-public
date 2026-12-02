"""The database's door for the goal and the call list (migration 20261231995600). The caller's token goes with every call; the database checks the role and every rule."""

# ruff: noqa: E501

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

REASONS = {"53400": "too_many_people", "23505": "already_on_the_list", "22023": "invalid"}


class OutgoingRefused(RepositoryError):
    """`reason` is a closed word: too_many_people, already_on_the_list, invalid."""

    reason = "invalid"

    def __init__(self, code: str = "") -> None:
        super().__init__(code)
        self.reason = REASONS.get(code, "invalid")


class OutgoingRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {code: OutgoingRefused for code in REASONS})

    def _call(self, token: str, fn: str, args: dict[str, Any]) -> Any:
        return self._rpc.call(token, fn, args)

    def goal(self, token: str, tenant: uuid.UUID, employee: uuid.UUID) -> str | None:
        out = self._call(token, "employee_goal_get", {"p_tenant_id": str(tenant), "p_employee_id": str(employee)})
        return out if isinstance(out, str) else None

    def set_goal(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, goal: str | None) -> str | None:
        out = self._call(token, "employee_goal_set", {"p_tenant_id": str(tenant), "p_employee_id": str(employee), "p_goal": goal})
        return out if isinstance(out, str) else None

    def people(self, token: str, tenant: uuid.UUID, employee: uuid.UUID) -> list[dict[str, Any]]:
        out = self._call(token, "employee_call_people_list", {"p_tenant_id": str(tenant), "p_employee_id": str(employee)})
        return [p for p in out if isinstance(p, dict)] if isinstance(out, list) else []

    def add(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, person: uuid.UUID, contact: uuid.UUID | None, name: str, phone: str, phone_key: str, how: str | None, agreed_on: dt.date | None, words: str | None) -> dict[str, Any]:
        out = self._call(token, "employee_call_person_add", {"p_tenant_id": str(tenant), "p_employee_id": str(employee), "p_id": str(person), "p_contact_id": str(contact) if contact else None, "p_name": name, "p_phone": phone,
                                                             "p_phone_key": phone_key, "p_how": how, "p_agreed_on": agreed_on.isoformat() if agreed_on else None, "p_words": words})
        return out if isinstance(out, dict) else {}

    def agree(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, person: uuid.UUID, how: str | None, agreed_on: dt.date | None, words: str | None) -> dict[str, Any]:
        out = self._call(token, "employee_call_person_agree", {"p_tenant_id": str(tenant), "p_employee_id": str(employee), "p_id": str(person), "p_how": how, "p_agreed_on": agreed_on.isoformat() if agreed_on else None, "p_words": words})
        return out if isinstance(out, dict) else {}

    def remove(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, person: uuid.UUID) -> bool:
        return self._call(token, "employee_call_person_remove", {"p_tenant_id": str(tenant), "p_employee_id": str(employee), "p_id": str(person)}) is True
