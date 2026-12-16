# ruff: noqa: E501
"""Staff controls for real outbound calls (docs/contracts/admin-outbound.md).
  GET  /v1/admin/telephony/outbound         owner, support, finance: the state (the API's switches, the pause, the cap, today's counts, refusals by closed word, the abandoned rate)
  POST /v1/admin/telephony/outbound/pause   owner staff: pause or resume ALL real outbound calls at once (a reason; one staff-log row)
  PUT  /v1/admin/telephony/outbound/limits  owner staff: the default daily cap of outbound calls per workspace (a reason; one staff-log row)
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.admin.routes import _guard
from app.admin_outbound.service import (
    LimitsIn,
    LimitsOut,
    OutboundService,
    OutboundStateOut,
    PauseIn,
    PauseOut,
)
from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import not_found

router = APIRouter(prefix="/v1/admin/telephony/outbound", tags=["admin"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _service(runtime: Runtime) -> OutboundService:
    if runtime.admin_outbound is None:
        raise not_found()
    return runtime.admin_outbound  # type: ignore[no-any-return]


@router.get("", response_model=OutboundStateOut)
def state(principal: PrincipalDep, runtime: RuntimeDep) -> OutboundStateOut:
    return _guard(lambda: _service(runtime).state(principal.token))


@router.post("/pause", response_model=PauseOut)
def pause(body: PauseIn, principal: PrincipalDep, runtime: RuntimeDep) -> PauseOut:
    return _guard(lambda: _service(runtime).pause(principal.token, body))


@router.put("/limits", response_model=LimitsOut)
def limits(body: LimitsIn, principal: PrincipalDep, runtime: RuntimeDep) -> LimitsOut:
    return _guard(lambda: _service(runtime).limits(principal.token, body))
