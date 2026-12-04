"""The database side of "Connect Instagram" (migrations 20261231994700 to 20261231994900): SECURITY DEFINER functions only. A person's calls carry THEIR token; the webhook, the callbacks and the
worker use the registered worker account's. No function takes or returns a Meta token."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError


class InstagramStateError(RepositoryError):
    """SM922: not in a state that allows this (a used or expired authorization or sign-in, too many open ones)."""


ERRORS: dict[str, type[RepositoryError]] = {"SM922": InstagramStateError}


class InstagramRepository(Protocol):
    # a person
    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def connect_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None: ...
    def reply_begin(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, text: str, key: uuid.UUID) -> dict[str, Any]: ...
    # the registered worker account
    def page_uses(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> dict[str, Any]: ...
    def state_use(self, worker_token: str, nonce: uuid.UUID, tenant_id: uuid.UUID, member_id: uuid.UUID) -> None: ...
    def connection(self, worker_token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def authorized(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, user_hash: str, nonce: uuid.UUID) -> None: ...
    def free(self, worker_token: str, tenant_id: uuid.UUID, ig_id: str, page_id: str) -> bool: ...
    def claim(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, ig_id: str, page_id: str, username: str) -> str: ...
    def flag(self, worker_token: str, tenant_id: uuid.UUID, ig_id: str, problem: str) -> None: ...
    def removed(self, worker_token: str, user_hash: str, issued_at: str | None) -> None: ...
    def delete_data(self, worker_token: str, user_hash: str, issued_at: str | None) -> None: ...
    def purges(self, worker_token: str, limit: int) -> list[dict[str, Any]]: ...
    def purged(self, worker_token: str, tenant_id: uuid.UUID, token: bool, signin: bool, signin_at: str | None) -> None: ...
    def checks_due(self, worker_token: str, limit: int) -> list[dict[str, Any]]: ...
    def inbound(self, worker_token: str, ig_id: str, mid: str, sender: str, kind: str, text: str | None, sent_at: str | None, optout: bool) -> dict[str, Any]: ...
    def echo(self, worker_token: str, ig_id: str, mid: str, to: str, kind: str, text: str | None, sent_at: str | None) -> dict[str, Any]: ...
    def unsent(self, worker_token: str, ig_id: str, mid: str) -> dict[str, Any]: ...
    def person_name(self, worker_token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, name: str, username: str) -> None: ...
    def reply_finish(self, worker_token: str, reply_id: uuid.UUID, status: str, mid: str | None, failure: str | None) -> None: ...


class PostgrestInstagramRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None, client: httpx.Client | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, ERRORS, client=client)

    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "instagram_status", {"p_tenant_id": str(tenant_id)})

    def connect_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "instagram_connect_start", {"p_tenant_id": str(tenant_id)})

    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.object(token, "instagram_disconnect", {"p_tenant_id": str(tenant_id)})

    def reply_begin(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, text: str, key: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "instagram_reply_begin", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_text": text, "p_key": str(key)})

    def page_uses(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_meta_page_uses", {"p_tenant_id": str(tenant_id), "p_page_id": page_id})

    def state_use(self, worker_token: str, nonce: uuid.UUID, tenant_id: uuid.UUID, member_id: uuid.UUID) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_state_use", {"p_nonce": str(nonce), "p_tenant_id": str(tenant_id), "p_member_id": str(member_id)})

    def connection(self, worker_token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_instagram_connection", {"p_tenant_id": str(tenant_id)})

    def authorized(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, user_hash: str, nonce: uuid.UUID) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_authorized", {"p_tenant_id": str(tenant_id), "p_member_id": str(member_id), "p_user_hash": user_hash, "p_nonce": str(nonce)})

    def free(self, worker_token: str, tenant_id: uuid.UUID, ig_id: str, page_id: str) -> bool:
        return self._rpc.call(worker_token, "scheduler_instagram_free", {"p_tenant_id": str(tenant_id), "p_ig_id": ig_id, "p_page_id": page_id}) is True

    def claim(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, ig_id: str, page_id: str, username: str) -> str:
        out = self._rpc.object(worker_token, "scheduler_instagram_claim", {"p_tenant_id": str(tenant_id), "p_member_id": str(member_id), "p_ig_id": ig_id, "p_page_id": page_id, "p_username": username or None})
        return str(out.get("result"))

    def flag(self, worker_token: str, tenant_id: uuid.UUID, ig_id: str, problem: str) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_flag", {"p_tenant_id": str(tenant_id), "p_ig_id": ig_id, "p_problem": problem})

    def removed(self, worker_token: str, user_hash: str, issued_at: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_removed", {"p_user_hash": user_hash, "p_issued_at": issued_at})

    def delete_data(self, worker_token: str, user_hash: str, issued_at: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_delete_data", {"p_user_hash": user_hash, "p_issued_at": issued_at})

    def purges(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(worker_token, "scheduler_instagram_purges", {"p_limit": limit})

    def purged(self, worker_token: str, tenant_id: uuid.UUID, token: bool, signin: bool, signin_at: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_purged", {"p_tenant_id": str(tenant_id), "p_token": token, "p_signin": signin, "p_signin_at": signin_at})

    def checks_due(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(worker_token, "scheduler_instagram_checks_due", {"p_limit": limit})

    def inbound(self, worker_token: str, ig_id: str, mid: str, sender: str, kind: str, text: str | None, sent_at: str | None, optout: bool) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_instagram_inbound", {"p_ig_id": ig_id, "p_mid": mid, "p_from": sender, "p_kind": kind, "p_text": text, "p_sent_at": sent_at, "p_optout": optout})

    def echo(self, worker_token: str, ig_id: str, mid: str, to: str, kind: str, text: str | None, sent_at: str | None) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_instagram_echo", {"p_ig_id": ig_id, "p_mid": mid, "p_to": to, "p_kind": kind, "p_text": text, "p_sent_at": sent_at})

    def unsent(self, worker_token: str, ig_id: str, mid: str) -> dict[str, Any]:
        return self._rpc.object(worker_token, "scheduler_instagram_unsent", {"p_ig_id": ig_id, "p_mid": mid})

    def person_name(self, worker_token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, name: str, username: str) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_person_name", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_name": name, "p_username": username or None})

    def reply_finish(self, worker_token: str, reply_id: uuid.UUID, status: str, mid: str | None, failure: str | None) -> None:
        self._rpc.object(worker_token, "scheduler_instagram_reply_finish", {"p_reply_id": str(reply_id), "p_status": status, "p_mid": mid, "p_failure": failure})
