"""POST /v1/internal/telephony/return-calls: the worker asks the API to call back people who hung up (app/telephony/return_calls.py). 404 for everybody while HUNG_UP_AUTO_CALL is off; 403 for anyone but the registered scheduler account.
NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

from fastapi import APIRouter, Depends

from app.auth.deps import PrincipalDep
from app.errors import ApiError, not_found
from app.outreach.dial_service import NotSchedulerError
from app.tasks.internal_routes import CallsIn, CallsOut, RuntimeDep


def _route_on(runtime: RuntimeDep) -> None:
    if getattr(runtime, "return_calls", None) is None:
        raise not_found()


router = APIRouter(prefix="/v1/internal/telephony", tags=["telephony"], dependencies=[Depends(_route_on)])


@router.post("/return-calls", response_model=CallsOut)
def return_calls(body: CallsIn, principal: PrincipalDep, runtime: RuntimeDep) -> CallsOut:
    service = runtime.return_calls
    if service is None:
        raise not_found()
    try:
        service.check(principal.token)
    except NotSchedulerError:
        raise ApiError(403, "forbidden", "Not allowed.") from None
    done = service.step(principal.token, body.limit)
    return CallsOut(collected=0, started=done.started, refused=done.refused, held=done.held, failed=done.failed)
