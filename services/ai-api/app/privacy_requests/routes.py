# ruff: noqa: E501
"""Privacy requests and grievances for staff (docs/contracts/admin-privacy-requests.md).
  GET  /v1/admin/privacy/grievances?status=open|overdue|all&cursor=   owner, support: the public grievances, oldest answer date first, with the days left
  GET  /v1/admin/privacy/grievances/{id}                owner, support: one case, name and contact MASKED, its staff log; the read is logged
  POST /v1/admin/privacy/grievances/{id}/open           owner, support: the full request (name, contact, text) after a reason; logged
  POST /v1/admin/privacy/grievances/{id}/status         owner, support: acknowledged, in_progress, resolved or rejected (a note to close); logged
  GET  /v1/admin/privacy/requests                       owner, support: the platform's open privacy queues (deletions with their waiting period, exports, erasures, workspace grievances) and counts
  POST /v1/admin/privacy/waitlist/remove                owner only: erase a waitlist person's entry on their request; logged
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from collections.abc import Callable
from typing import Annotated, Literal, TypeVar

from fastapi import APIRouter, Depends, Query

from app.admin.routes import _guard
from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import ApiError, not_found
from app.privacy_requests.service import (
    GrievanceDetailOut,
    GrievancePageOut,
    OpenIn,
    OpenOut,
    OutcomeIn,
    OutcomeOut,
    PrivacyService,
    QueueOut,
    RemoveIn,
    RemoveOut,
    StepNotPossibleError,
)

router = APIRouter(prefix="/v1/admin/privacy", tags=["admin"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
T = TypeVar("T")


def _service(runtime: Runtime) -> PrivacyService:
    if runtime.privacy_requests is None:
        raise not_found()
    return runtime.privacy_requests  # type: ignore[no-any-return]


def _steps(call: Callable[[], T]) -> T:
    try:
        return _guard(call)
    except StepNotPossibleError:
        raise ApiError(409, "step_not_possible", "That step cannot follow the current one. A closed request stays closed.") from None


@router.get("/grievances", response_model=GrievancePageOut)
def grievances(principal: PrincipalDep, runtime: RuntimeDep, status: Literal["open", "overdue", "all"] = "open", limit: Annotated[int, Query(ge=1, le=100)] = 50, cursor: Annotated[str | None, Query(max_length=400)] = None) -> GrievancePageOut:
    return _steps(lambda: _service(runtime).grievances(principal.token, status, limit, cursor))


@router.get("/grievances/{grievance_id}", response_model=GrievanceDetailOut)
def grievance(grievance_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep) -> GrievanceDetailOut:
    return _steps(lambda: _service(runtime).get(principal.token, grievance_id))


@router.post("/grievances/{grievance_id}/open", response_model=OpenOut)
def open_one(grievance_id: uuid.UUID, body: OpenIn, principal: PrincipalDep, runtime: RuntimeDep) -> OpenOut:
    return _steps(lambda: _service(runtime).open(principal.token, grievance_id, body))


@router.post("/grievances/{grievance_id}/status", response_model=OutcomeOut)
def status(grievance_id: uuid.UUID, body: OutcomeIn, principal: PrincipalDep, runtime: RuntimeDep) -> OutcomeOut:
    return _steps(lambda: _service(runtime).outcome(principal.token, grievance_id, body))


@router.get("/requests", response_model=QueueOut)
def requests(principal: PrincipalDep, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=200)] = 100) -> QueueOut:
    return _steps(lambda: _service(runtime).queue(principal.token, limit))


@router.post("/waitlist/remove", response_model=RemoveOut)
def waitlist_remove(body: RemoveIn, principal: PrincipalDep, runtime: RuntimeDep) -> RemoveOut:
    return _steps(lambda: _service(runtime).waitlist_remove(principal.token, body))
