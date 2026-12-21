"""The database side of "Connect with Facebook" (migrations 20261231994400 onwards): SECURITY DEFINER functions only. A person's calls carry THEIR token; the ones the public doors and the worker
need carry the registered worker account's. No function takes or returns a Facebook token."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError


class MetaLinkStateError(RepositoryError):
    """SM921: not in a state that allows this (a used or expired authorization or sign-in, too many open ones)."""


ERRORS: dict[str, type[RepositoryError]] = {"SM921": MetaLinkStateError}


class MetaLeadsRepository(Protocol):
    # a person (Owner or Admin)
    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def connect_start(self, token: str, tenant_id: uuid.UUID, consent_text_version: str | None) -> dict[str, Any]: ...
    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None: ...
    def fetch_outcome(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def fetch_outcome_since(self, token: str, tenant_id: uuid.UUID, since: datetime) -> dict[str, Any]: ...
    # the registered worker account
    def state_use(self, worker_token: str, nonce: uuid.UUID, tenant_id: uuid.UUID, member_id: uuid.UUID) -> None: ...
    def connection(self, worker_token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def authorized(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, user_hash: str, nonce: uuid.UUID) -> dict[str, Any]: ...
    def page_free(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> bool: ...
    def claim_page(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, page_id: str, page_name: str) -> str: ...
    def flag(self, worker_token: str, tenant_id: uuid.UUID, page_id: str, problem: str) -> None: ...
    def purges(self, worker_token: str, limit: int) -> list[dict[str, Any]]: ...
    def purged(self, worker_token: str, tenant_id: uuid.UUID, token: bool, signin: bool, signin_at: str | None) -> None: ...
    def receive(self, worker_token: str, leads: list[dict[str, str | None]]) -> dict[str, Any]: ...
    def receive_fetched(self, worker_token: str, tenant_id: uuid.UUID, page_id: str, leads: list[dict[str, str | None]]) -> dict[str, Any]: ...
    def claim(self, worker_token: str, limit: int) -> list[dict[str, Any]]: ...
    def apply(self, worker_token: str, item_id: uuid.UUID, row: dict[str, Any]) -> dict[str, Any]: ...
    def fail(self, worker_token: str, item_id: uuid.UUID, reason: str, permanent: bool) -> None: ...
    def defer(self, worker_token: str, item_id: uuid.UUID, reason: str, seconds: int) -> None: ...
    def removed(self, worker_token: str, user_hash: str, issued_at: str | None) -> None: ...
    def delete_data(self, worker_token: str, user_hash: str, code: str, issued_at: str | None) -> None: ...
    def deletion_status(self, worker_token: str, code: str) -> dict[str, Any]: ...
    def checks_due(self, worker_token: str, limit: int) -> list[dict[str, Any]]: ...


class PostgrestMetaLeadsRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None, client: httpx.Client | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, ERRORS, client=client)

    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "meta_leads_status", {"p_tenant_id": str(tenant_id)})

    def connect_start(self, token: str, tenant_id: uuid.UUID, consent_text_version: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "meta_leads_connect_start", {"p_tenant_id": str(tenant_id), "p_consent_text_version": consent_text_version})

    def state_use(self, worker_token: str, nonce: uuid.UUID, tenant_id: uuid.UUID, member_id: uuid.UUID) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_state_use", {"p_nonce": str(nonce), "p_tenant_id": str(tenant_id), "p_member_id": str(member_id)})

    def connection(self, worker_token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_leads_connection", {"p_tenant_id": str(tenant_id)})

    def authorized(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, user_hash: str, nonce: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_leads_authorized", {"p_tenant_id": str(tenant_id), "p_member_id": str(member_id), "p_user_hash": user_hash, "p_nonce": str(nonce)})

    def page_free(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> bool:
        return self._rpc.call(worker_token, "scheduler_meta_leads_page_free", {"p_tenant_id": str(tenant_id), "p_page_id": page_id}) is True

    def claim_page(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, page_id: str, page_name: str) -> str:
        return str(self._rpc.object(worker_token, "scheduler_meta_leads_claim_page", {"p_tenant_id": str(tenant_id), "p_member_id": str(member_id), "p_page_id": page_id, "p_page_name": page_name}).get("result"))

    def flag(self, worker_token: str, tenant_id: uuid.UUID, page_id: str, problem: str) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_flag", {"p_tenant_id": str(tenant_id), "p_page_id": page_id, "p_problem": problem})

    def purges(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(worker_token, "scheduler_meta_leads_purges", {"p_limit": limit})

    def purged(self, worker_token: str, tenant_id: uuid.UUID, token: bool, signin: bool, signin_at: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_purged", {"p_tenant_id": str(tenant_id), "p_token": token, "p_signin": signin, "p_signin_at": signin_at})

    def receive(self, worker_token: str, leads: list[dict[str, str | None]]) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_leads_receive", {"p_items": leads})

    def fetch_outcome(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "meta_leads_fetch_outcome", {"p_tenant_id": str(tenant_id)})

    def fetch_outcome_since(self, token: str, tenant_id: uuid.UUID, since: datetime) -> dict[str, Any]:
        """The leads queued since `since` (migration 20261231998610): what ONE press brought, never the presses before it."""
        return self._rpc.object(token, "meta_leads_fetch_outcome_since", {"p_tenant_id": str(tenant_id), "p_since": since.astimezone(UTC).isoformat()})

    def receive_fetched(self, worker_token: str, tenant_id: uuid.UUID, page_id: str, leads: list[dict[str, str | None]]) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_leads_receive_fetched", {"p_tenant_id": str(tenant_id), "p_page_id": page_id, "p_items": leads})

    def claim(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(worker_token, "scheduler_meta_leads_claim", {"p_limit": limit})

    def apply(self, worker_token: str, item_id: uuid.UUID, row: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_leads_apply", {"p_item_id": str(item_id), "p_row": row})

    def fail(self, worker_token: str, item_id: uuid.UUID, reason: str, permanent: bool) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_fail", {"p_item_id": str(item_id), "p_reason": reason, "p_permanent": permanent})

    def defer(self, worker_token: str, item_id: uuid.UUID, reason: str, seconds: int) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_defer", {"p_item_id": str(item_id), "p_reason": reason, "p_seconds": seconds})

    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.object(token, "meta_leads_disconnect", {"p_tenant_id": str(tenant_id)})

    def removed(self, worker_token: str, user_hash: str, issued_at: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_removed", {"p_user_hash": user_hash, "p_issued_at": issued_at})

    def delete_data(self, worker_token: str, user_hash: str, code: str, issued_at: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_meta_leads_delete_data", {"p_user_hash": user_hash, "p_code": code, "p_issued_at": issued_at})

    def deletion_status(self, worker_token: str, code: str) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_leads_deletion_status", {"p_code": code})

    def checks_due(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(worker_token, "scheduler_meta_leads_checks_due", {"p_limit": limit})
