# ruff: noqa: E501
"""The notice board (docs/contracts/notices.md).
  GET  /v1/public/notices                  no sign-in: the live notices for everyone (the sign-in pages)
  GET  /v1/tenants/{t}/notices             any member: the same plus those addressed to this workspace
  GET  /v1/admin/notices                   owner, support: every notice with its state
  POST /v1/admin/notices                   owner, support: write one (every write is in the staff log)
  POST /v1/admin/notices/{id}/end          owner, support: end it now (no delete)
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.admin.routes import _guard
from app.auth.deps import PrincipalDep, Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import not_found
from app.notices.service import LiveNoticesOut, NoticeIn, NoticeOut, NoticeService, NoticesOut

admin_router = APIRouter(prefix="/v1/admin/notices", tags=["notices"])
public_router = APIRouter(prefix="/v1/public/notices", tags=["notices"])
tenant_router = APIRouter(prefix="/v1/tenants/{tenant_id}/notices", tags=["notices"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Member = Annotated[TenantContext, Depends(require_tenant_role())]


def _service(runtime: Runtime) -> NoticeService:
    if runtime.notices is None:
        raise not_found()
    return runtime.notices  # type: ignore[no-any-return]


@public_router.get("", response_model=LiveNoticesOut)
def public(runtime: RuntimeDep) -> JSONResponse:
    out = _service(runtime).public()
    return JSONResponse(out.model_dump(mode="json"), headers={"Cache-Control": "public, max-age=15"})


@tenant_router.get("", response_model=LiveNoticesOut)
def tenant(ctx: Member, runtime: RuntimeDep) -> LiveNoticesOut:
    return _service(runtime).tenant(ctx.principal.token, ctx.tenant.id)


@admin_router.get("", response_model=NoticesOut)
def listing(principal: PrincipalDep, runtime: RuntimeDep) -> NoticesOut:
    return _guard(lambda: _service(runtime).list(principal.token))


@admin_router.post("", response_model=NoticeOut, status_code=201)
def create(body: NoticeIn, principal: PrincipalDep, runtime: RuntimeDep) -> NoticeOut:
    return _guard(lambda: _service(runtime).create(principal.token, body))


@admin_router.post("/{notice_id}/end", response_model=NoticeOut)
def end(notice_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep) -> NoticeOut:
    return _guard(lambda: _service(runtime).end(principal.token, notice_id))
