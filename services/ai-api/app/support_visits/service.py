"""Models, database calls and service for support visit requests (docs/contracts/support-visit-requests.md). The database decides who may and what a request is; this is its door."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.admin.service import ERRORS as ADMIN_ERRORS
from app.rpc_base import RpcClient

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VisitRequestIn(_Out):
    reason_text: Reason


class VisitRequestOut(_Out):
    requested: bool
    reason: Literal["not_required"] | None = None   # requested=false: the workspace never asked to be asked first, open the business with a reason as usual
    id: uuid.UUID | None = None
    state: Literal["open"] | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None


class OpenRequestOut(_Out):
    id: uuid.UUID
    reason: str
    requested_at: datetime
    expires_at: datetime


class OpenRequestsOut(_Out):
    items: list[OpenRequestOut]


class DecisionOut(_Out):
    decided: Literal["allowed", "declined"]
    require_ok: bool
    approved_until: datetime | None = None


class VisitRepository(Protocol):
    def request(self, token: str, tenant_id: uuid.UUID, reason_text: str) -> dict[str, Any]: ...
    def open_requests(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def decide(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, allow: bool) -> dict[str, Any]: ...


class PostgrestVisitRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, ADMIN_ERRORS, client=client)

    def request(self, token: str, tenant_id: uuid.UUID, reason_text: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_access_request", {"p_tenant_id": str(tenant_id), "p_reason_text": reason_text})

    def open_requests(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "support_access_requests", {"p_tenant_id": str(tenant_id)})

    def decide(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, allow: bool) -> dict[str, Any]:
        return self._rpc.object(token, "support_access_decide", {"p_tenant_id": str(tenant_id), "p_request_id": str(request_id), "p_allow": allow})


class VisitService:
    def __init__(self, repo: VisitRepository) -> None:
        self._repo = repo

    def request(self, token: str, tenant_id: uuid.UUID, body: VisitRequestIn) -> VisitRequestOut:
        return VisitRequestOut.model_validate(self._repo.request(token, tenant_id, body.reason_text))

    def open_requests(self, token: str, tenant_id: uuid.UUID) -> OpenRequestsOut:
        return OpenRequestsOut.model_validate(self._repo.open_requests(token, tenant_id))

    def decide(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, allow: bool) -> DecisionOut:
        return DecisionOut.model_validate(self._repo.decide(token, tenant_id, request_id, allow))
