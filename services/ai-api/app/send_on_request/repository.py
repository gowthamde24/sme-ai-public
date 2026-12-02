"""send-on-request behind an interface (Supabase PostgREST; migration 20261231995300). Every call carries the CALLER's token (the Owner, Admin or Sales) or the registered scheduler account's (the worker); the database checks the role."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Protocol

from app.rpc_base import RpcClient


class SendOnRequestRepository(Protocol):
    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def save(self, token: str, tenant_id: uuid.UUID, patch: dict[str, Any]) -> dict[str, Any]: ...
    def whatsapp_connected(self, token: str, tenant_id: uuid.UUID) -> bool: ...
    def log(self, token: str, tenant_id: uuid.UUID, limit: int, before: tuple[datetime, uuid.UUID] | None) -> dict[str, Any]: ...
    def today_count(self, token: str, tenant_id: uuid.UUID) -> int: ...
    # the worker
    def worker_settings(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def worker_log(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, kind: str, what: list[str], outcome: str, reason: str | None) -> dict[str, Any]: ...
    def worker_sent_today(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> int: ...
    def worker_items(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def worker_submit(self, token: str, enquiry_id: uuid.UUID, kind: str, text: str, language: str, gloss_en: str | None, photo_ids: list[str]) -> dict[str, Any]: ...


class PostgrestSendOnRequestRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "send_on_request_get", {"p_tenant_id": str(tenant_id)})

    def save(self, token: str, tenant_id: uuid.UUID, patch: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(token, "send_on_request_set", {"p_tenant_id": str(tenant_id), "p_patch": patch})

    def whatsapp_connected(self, token: str, tenant_id: uuid.UUID) -> bool:
        """True only when the workspace has a WhatsApp account whose status is 'active'; any doubt or error is False (the screen then says nothing is sent)."""
        try:
            got = self._rpc.object(token, "whatsapp_account_get", {"p_tenant_id": str(tenant_id)})
        except Exception:  # noqa: BLE001 - an unreadable connection is "not connected"
            return False
        return bool(got.get("configured")) and got.get("status") == "active"

    def log(self, token: str, tenant_id: uuid.UUID, limit: int, before: tuple[datetime, uuid.UUID] | None) -> dict[str, Any]:
        return self._rpc.object(token, "send_on_request_log_list", {"p_tenant_id": str(tenant_id), "p_limit": limit, "p_before": before[0].isoformat() if before else None, "p_before_id": str(before[1]) if before else None})

    def today_count(self, token: str, tenant_id: uuid.UUID) -> int:
        out = self._rpc.call(token, "send_on_request_today_count", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, int) and not isinstance(out, bool) and out >= 0 else 0

    def worker_settings(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_send_on_request_settings", {"p_tenant_id": str(tenant_id)})

    def worker_log(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, kind: str, what: list[str], outcome: str, reason: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_send_on_request_log", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_kind": kind, "p_what": what, "p_outcome": outcome, "p_reason": reason})

    def worker_sent_today(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> int:
        out = self._rpc.call(token, "scheduler_send_on_request_sent_today", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})
        return out if isinstance(out, int) and not isinstance(out, bool) and out >= 0 else 10**6   # an unreadable count is over any limit

    def worker_items(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_send_on_request_items", {"p_tenant_id": str(tenant_id)})

    def worker_submit(self, token: str, enquiry_id: uuid.UUID, kind: str, text: str, language: str, gloss_en: str | None, photo_ids: list[str]) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_send_on_request_submit", {"p_enquiry_id": str(enquiry_id), "p_kind": kind, "p_text": text, "p_language": language, "p_gloss_en": gloss_en, "p_photo_ids": photo_ids})
