# ruff: noqa: E501
"""The data side of the "assistant is away" reply (migration 20261231997901): the Owner's switch and texts, and the worker's two calls."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from app.rpc_base import RpcClient


class AwayReplyRepository(Protocol):
    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def set(self, token: str, tenant_id: uuid.UUID, enabled: bool, texts: dict[str, str]) -> dict[str, Any]: ...
    def pending(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str) -> dict[str, Any]: ...


class PostgrestAwayReplyRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "away_reply_get", {"p_tenant_id": str(tenant_id)})

    def set(self, token: str, tenant_id: uuid.UUID, enabled: bool, texts: dict[str, str]) -> dict[str, Any]:
        return self._rpc.object(token, "away_reply_set", {"p_tenant_id": str(tenant_id), "p_enabled": enabled, "p_texts": texts})

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_away_reply_pending", {"p_limit": limit})

    def claim_failed(self, token: str, kind: str, ref: uuid.UUID) -> dict[str, Any]:
        """This row could not be handled: it waits before it is offered again (app/claim_waits.py)."""
        return self._rpc.object(token, "scheduler_claim_failed", {"p_kind": kind, "p_ref": str(ref)})

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_away_reply_submit", {"p_enquiry_id": str(enquiry_id), "p_text": text, "p_language": language})
