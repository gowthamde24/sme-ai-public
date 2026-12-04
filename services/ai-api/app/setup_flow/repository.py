"""The database's door for setup flows (migration 20261231995700). The caller's token goes with every call; the database checks the role and every rule."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

REASONS = {"22023": "invalid", "55000": "not_editable"}


class FlowRefused(RepositoryError):
    """`reason` is a closed word: invalid, not_editable."""

    reason = "invalid"

    def __init__(self, code: str = "") -> None:
        super().__init__(code)
        self.reason = REASONS.get(code, "invalid")


class SetupFlowRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {code: FlowRefused for code in REASONS})

    def create(self, token: str, tenant: uuid.UUID, flow: uuid.UUID, employee: uuid.UUID, sentence: str, channel: str, questions: list[str], needs: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "setup_flow_create", {"p_tenant_id": str(tenant), "p_id": str(flow), "p_employee_id": str(employee), "p_sentence": sentence, "p_channel": channel, "p_questions": questions, "p_needs": needs})

    def get(self, token: str, tenant: uuid.UUID, flow: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "setup_flow_get", {"p_tenant_id": str(tenant), "p_id": str(flow)})

    def flows(self, token: str, tenant: uuid.UUID, limit: int, before: str | None, before_id: str | None) -> list[dict[str, Any]]:
        out = self._rpc.call(token, "setup_flow_list", {"p_tenant_id": str(tenant), "p_limit": limit, "p_before": before, "p_before_id": before_id})
        return [f for f in out if isinstance(f, dict)] if isinstance(out, list) else []

    def plan_set(self, token: str, tenant: uuid.UUID, flow: uuid.UUID, questions: list[str] | None, photo_ids: list[str] | None, remove: list[str] | None) -> dict[str, Any]:
        return self._rpc.object(token, "setup_flow_plan_set", {"p_tenant_id": str(tenant), "p_id": str(flow), "p_questions": questions, "p_photo_ids": photo_ids, "p_remove_person_ids": remove})

    def restore(self, token: str, tenant: uuid.UUID, flow: uuid.UUID, person_ids: list[str]) -> dict[str, Any]:
        return self._rpc.object(token, "setup_flow_people_restore", {"p_tenant_id": str(tenant), "p_id": str(flow), "p_person_ids": person_ids})

    def approve(self, token: str, tenant: uuid.UUID, flow: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "setup_flow_approve", {"p_tenant_id": str(tenant), "p_id": str(flow)})

    def cancel(self, token: str, tenant: uuid.UUID, flow: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "setup_flow_cancel", {"p_tenant_id": str(tenant), "p_id": str(flow)})
