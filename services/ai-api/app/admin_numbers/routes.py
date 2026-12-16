# ruff: noqa: E501
"""Staff console: telephony stock and provider expiry dates (docs/contracts/admin-numbers-channels.md).
  GET  /v1/admin/telephony/stock                    owner, support, finance: channels and the provider balance as recorded, numbers for sale at VoiceLink, our numbers with their dates
  GET  /v1/admin/provider-expiries                  owner, support, finance: every expiry date with the days left
  PUT  /v1/admin/provider-expiries                  owner: set (or move) a date; a reason; one staff log row
  POST /v1/admin/provider-expiries/{id}/remove      owner: remove one; a reason; one staff log row
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.admin.routes import _guard
from app.admin_numbers.service import (
    AdminNumbersService,
    ExpiriesOut,
    ExpiryIn,
    ExpiryOut,
    ExpiryRemoveIn,
    TelephonyStockOut,
)
from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import not_found

router = APIRouter(prefix="/v1/admin", tags=["admin"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _service(runtime: Runtime) -> AdminNumbersService:
    if getattr(runtime, "admin_numbers", None) is None:
        raise not_found()
    return runtime.admin_numbers  # type: ignore[no-any-return]


@router.get("/telephony/stock", response_model=TelephonyStockOut)
def telephony_stock(principal: PrincipalDep, runtime: RuntimeDep) -> TelephonyStockOut:
    return _guard(lambda: _service(runtime).stock(principal.token))


@router.get("/provider-expiries", response_model=ExpiriesOut)
def expiries(principal: PrincipalDep, runtime: RuntimeDep) -> ExpiriesOut:
    return _guard(lambda: _service(runtime).expiries(principal.token))


@router.put("/provider-expiries", response_model=ExpiryOut)
def expiry_set(body: ExpiryIn, principal: PrincipalDep, runtime: RuntimeDep) -> ExpiryOut:
    return _guard(lambda: _service(runtime).expiry_set(principal.token, body))


@router.post("/provider-expiries/{expiry_id}/remove")
def expiry_remove(expiry_id: uuid.UUID, body: ExpiryRemoveIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, bool]:
    return _guard(lambda: _service(runtime).expiry_remove(principal.token, expiry_id, body))
