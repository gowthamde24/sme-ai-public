"""POST /v1/internal/outreach/dial: the worker asks the API to place ONE speed-to-lead call (docs/contracts/outreach-dialer.md). Off (404) unless OUTREACH_DIAL_ROUTE is on; only the registered scheduler account
may call it (403 otherwise); the gate of every call is the one of PlivoOutbound.place. NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import ApiError, not_found
from app.outreach.dial_service import NotSchedulerError, OutreachDialService

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _route_on(runtime: RuntimeDep) -> None:
    """The route does not exist (404 for EVERYBODY, signed in or not) unless OUTREACH_DIAL_ROUTE is on. A router dependency, so it runs before the sign-in is read."""
    if getattr(runtime, "outreach_dial", None) is None:
        raise not_found()


router = APIRouter(prefix="/v1/internal/outreach", tags=["outreach"], dependencies=[Depends(_route_on)])


class DialIn(BaseModel):
    model_config = ConfigDict(extra="ignore")   # the database's work item may carry more than the placer needs
    tenant_id: uuid.UUID
    item_id: uuid.UUID
    phone: str = Field(min_length=5, max_length=32)
    language: str = Field(default="en", max_length=8)
    lead_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    owner_kind: str | None = Field(default=None, max_length=16)


class DialOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: str   # accepted | refused | already_called | unknown (the call's result is written later, by the worker's sweep)
    call_id: str | None = None
    reason: str | None = None


def _service(runtime: Runtime) -> OutreachDialService:
    if getattr(runtime, "outreach_dial", None) is None:
        raise not_found()
    return runtime.outreach_dial  # type: ignore[no-any-return]


@router.post("/dial", response_model=DialOut)
def dial(body: DialIn, principal: PrincipalDep, runtime: RuntimeDep) -> DialOut:
    service = _service(runtime)
    try:
        service.check(principal.token)
    except NotSchedulerError:
        raise ApiError(403, "forbidden", "Not allowed.") from None
    return DialOut(**service.dial(principal.token, body.model_dump(mode="json")))
