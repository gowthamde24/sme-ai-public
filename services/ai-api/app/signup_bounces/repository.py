"""The database's side of the mail events (migration 20261231995400): scheduler account for the receiver and the senders, the signed-in person for their own delivery word."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.rpc_base import RpcClient


class PostgrestMailEventRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def record(self, token: str, event_id: str, kind: str, email_hash: str, purpose: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_mail_event_record", {"p_event_id": event_id, "p_kind": kind, "p_email_hash": email_hash, "p_purpose": purpose})

    def delivery(self, token: str, email_hash: str) -> str:
        out = self._rpc.call(token, "mail_delivery_state", {"p_email_hash": email_hash})
        return out if isinstance(out, str) else "unknown"

    def suppressed(self, token: str, email_hash: str) -> bool:
        return self._rpc.call(token, "scheduler_mail_suppressed", {"p_email_hash": email_hash}) is True
