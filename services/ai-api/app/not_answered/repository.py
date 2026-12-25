"""public.unanswered_question_* (migration 20261231998830) for the shop, with the caller's own token. The calls and the WhatsApp worker write with their own account (inbound_store.CallRow, autoreply/repository.py)."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient


class NotAnsweredRepository(Protocol):
    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def close(self, token: str, tenant_id: uuid.UUID, ids: Sequence[str], state: str) -> None: ...


class PostgrestNotAnsweredRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {}, client=client)

    def close(self, token: str, tenant_id: uuid.UUID, ids: Sequence[str], state: str) -> None:
        self._rpc.call(token, "unanswered_question_close", {"p_tenant_id": str(tenant_id), "p_ids": ids, "p_state": state})

    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._rpc.array(token, "unanswered_question_list", {"p_tenant_id": str(tenant_id)})
