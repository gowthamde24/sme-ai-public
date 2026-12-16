"""The staff side of privacy requests and grievances (docs/contracts/admin-privacy-requests.md; migration 20261231998270). Models, database calls and service."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.admin.service import ERRORS as ADMIN_ERRORS
from app.admin.service import BadCursorError, _dec, _enc
from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]   # the staff log's reason_text allows 3 to 300 characters
Kind = Literal["access", "correction", "erasure", "withdraw_consent", "complaint", "other"]
Status = Literal["received", "acknowledged", "in_progress", "resolved", "rejected"]


class StepNotPossibleError(RepositoryError):
    """SM950: that status cannot follow the current one (a closed request stays closed; no going back)."""


ERRORS = {**ADMIN_ERRORS, "SM950": StepNotPossibleError}


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GrievanceRowOut(_Out):
    id: uuid.UUID
    reference: str
    kind: Kind
    status: Status
    language: str | None = None
    received_at: datetime
    due_at: datetime
    days_left: int   # whole days to the answer date (India calendar); negative = overdue
    overdue: bool


class GrievancePageOut(_Out):
    items: list[GrievanceRowOut]
    next_cursor: str | None = None


class EventOut(_Out):
    at: datetime
    kind: Literal["opened", "status"]
    note: str | None = None


class GrievanceDetailOut(_Out):
    """What the console's detail view shows: the name and the contact MASKED (open the case with a reason to see them), the staff log of the case."""

    id: uuid.UUID
    reference: str
    name: str
    contact: str
    kind: Kind
    details: str
    language: str | None = None
    status: Status
    received_at: datetime
    due_at: datetime
    days_left: int
    overdue: bool
    closed_at: datetime | None = None
    resolution_note: str | None = None
    events: list[EventOut]


class WorkspaceGrievanceRowOut(_Out):
    id: uuid.UUID
    tenant_id: uuid.UUID
    business_name: str
    kind: Kind
    status: Status
    received_at: datetime
    due_at: datetime
    days_left: int
    overdue: bool


class DeletionRowOut(_Out):
    id: uuid.UUID
    kind: Literal["account", "workspace"]
    status: Literal["scheduled", "blocked"]
    tenant_id: uuid.UUID | None = None
    business_name: str | None = None
    requested_at: datetime
    execute_after: datetime
    days_left: int   # the waiting period still to run; it is never cut short from the console
    blocked_reason: str | None = None


class ExportRowOut(_Out):
    id: uuid.UUID
    scope: Literal["person", "workspace"]
    status: Literal["queued", "running"]
    tenant_id: uuid.UUID | None = None
    requested_at: datetime


class ErasureRowOut(_Out):
    id: uuid.UUID
    scope: str
    status: str
    tenant_id: uuid.UUID
    business_name: str
    requested_at: datetime
    execute_after: datetime


class QueueOut(_Out):
    grievances: list[GrievanceRowOut]
    workspace_grievances: list[WorkspaceGrievanceRowOut]
    deletions: list[DeletionRowOut]
    exports: list[ExportRowOut]
    erasures: list[ErasureRowOut]
    counts: dict[str, int]


class OpenIn(_Out):
    reason_text: Reason


class OpenOut(_Out):
    id: uuid.UUID
    reference: str
    name: str
    contact: str
    kind: Kind
    details: str
    language: str | None = None
    status: Status
    received_at: datetime
    due_at: datetime
    days_left: int
    overdue: bool
    closed_at: datetime | None = None
    resolution_note: str | None = None


class OutcomeIn(_Out):
    status: Literal["acknowledged", "in_progress", "resolved", "rejected"]
    note: Note | None = None


class OutcomeOut(_Out):
    id: uuid.UUID
    reference: str
    status: Status
    due_at: datetime
    days_left: int
    closed_at: datetime | None = None
    changed: bool


class RemoveIn(_Out):
    contact: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    reason_text: Reason


class RemoveOut(_Out):
    removed: int


class PrivacyRepository(Protocol):
    def queue(self, token: str, limit: int) -> dict[str, Any]: ...
    def grievances(self, token: str, status: str, after: tuple[str, uuid.UUID] | None, limit: int) -> dict[str, Any]: ...
    def get(self, token: str, grievance_id: uuid.UUID) -> dict[str, Any]: ...
    def open(self, token: str, grievance_id: uuid.UUID, reason_text: str) -> dict[str, Any]: ...
    def outcome(self, token: str, grievance_id: uuid.UUID, status: str, note: str | None) -> dict[str, Any]: ...
    def waitlist_remove(self, token: str, contact: str, reason_text: str) -> dict[str, Any]: ...


class PostgrestPrivacyRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, ERRORS, client=client)

    def queue(self, token: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_privacy_queue", {"p_limit": limit})

    def grievances(self, token: str, status: str, after: tuple[str, uuid.UUID] | None, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_privacy_grievances", {"p_status": status, "p_after_due": after[0] if after else None, "p_after_id": str(after[1]) if after else None, "p_limit": limit})

    def get(self, token: str, grievance_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "admin_public_grievance_get", {"p_id": str(grievance_id)})

    def open(self, token: str, grievance_id: uuid.UUID, reason_text: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_public_grievance_open", {"p_id": str(grievance_id), "p_reason_text": reason_text})

    def outcome(self, token: str, grievance_id: uuid.UUID, status: str, note: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_public_grievance_status", {"p_id": str(grievance_id), "p_status": status, "p_note": note})

    def waitlist_remove(self, token: str, contact: str, reason_text: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_waitlist_remove", {"p_contact": contact, "p_reason_text": reason_text})


class PrivacyService:
    def __init__(self, repo: PrivacyRepository) -> None:
        self._repo = repo

    def queue(self, token: str, limit: int) -> QueueOut:
        return QueueOut.model_validate(self._repo.queue(token, limit))

    def grievances(self, token: str, status: str, limit: int, cursor: str | None) -> GrievancePageOut:
        after: tuple[str, uuid.UUID] | None = None
        if cursor:
            d = _dec(cursor)
            try:
                after = (datetime.fromisoformat(str(d["t"])).isoformat(), uuid.UUID(str(d["i"])))
            except (KeyError, ValueError):
                raise BadCursorError(cursor) from None
        got = self._repo.grievances(token, status, after, limit)
        nxt = got.get("next")
        return GrievancePageOut(items=[GrievanceRowOut.model_validate(x) for x in got["items"]], next_cursor=_enc({"t": nxt["after_due"], "i": nxt["after_id"]}) if nxt else None)

    def get(self, token: str, grievance_id: uuid.UUID) -> GrievanceDetailOut:
        return GrievanceDetailOut.model_validate(self._repo.get(token, grievance_id))

    def open(self, token: str, grievance_id: uuid.UUID, body: OpenIn) -> OpenOut:
        return OpenOut.model_validate(self._repo.open(token, grievance_id, body.reason_text))

    def outcome(self, token: str, grievance_id: uuid.UUID, body: OutcomeIn) -> OutcomeOut:
        return OutcomeOut.model_validate(self._repo.outcome(token, grievance_id, body.status, body.note or None))

    def waitlist_remove(self, token: str, body: RemoveIn) -> RemoveOut:
        return RemoveOut.model_validate(self._repo.waitlist_remove(token, body.contact, body.reason_text))
