"""POST /v1/internal/tasks/calls: the worker asks the API to go one step further with the approved call lists (app/tasks/call_step.py). 404 for everybody while TASKS_DIALER names no real dialer; 403 for anyone but the
registered scheduler account. NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import ApiError, not_found
from app.outreach.dial_service import NotSchedulerError

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _route_on(runtime: RuntimeDep) -> None:
    if getattr(runtime, "task_calls", None) is None:
        raise not_found()


router = APIRouter(
    prefix="/v1/internal/tasks", tags=["tasks"], dependencies=[Depends(_route_on)]
)


class CallsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=5, ge=1, le=5)


class CallsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    collected: int
    started: int
    refused: int
    held: int
    failed: int


@router.post("/calls", response_model=CallsOut)
def calls(body: CallsIn, principal: PrincipalDep, runtime: RuntimeDep) -> CallsOut:
    service = runtime.task_calls
    if service is None:
        raise not_found()
    try:
        service.check(principal.token)
    except NotSchedulerError:
        raise ApiError(403, "forbidden", "Not allowed.") from None
    done = service.step(principal.token, body.limit)
    return CallsOut(
        collected=done.collected,
        started=done.started,
        refused=done.refused,
        held=done.held,
        failed=done.failed,
    )
