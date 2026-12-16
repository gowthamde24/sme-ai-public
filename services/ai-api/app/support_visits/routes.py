# ruff: noqa: E501
"""Support visit requests (docs/contracts/support-visit-requests.md).
  POST /v1/admin/businesses/{t}/access-request                  staff (owner, support): ask the shop owner for a visit, with a short reason (only when the workspace turned Require my OK on)
  GET  /v1/tenants/{t}/support-access/requests                  the Owner: the open requests
  POST /v1/tenants/{t}/support-access/requests/{id}/allow       the Owner (2nd factor): say yes (the same 30-minute approval as before)
  POST /v1/tenants/{t}/support-access/requests/{id}/decline     the Owner: not now
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.admin.routes import _guard
from app.auth.deps import PrincipalDep, Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import not_found
from app.support_visits.service import (
    DecisionOut,
    OpenRequestsOut,
    VisitRequestIn,
    VisitRequestOut,
    VisitService,
)
from app.tenancy.models import Role

admin_router = APIRouter(prefix="/v1/admin/businesses/{tenant_id}/access-request", tags=["admin"])
tenant_router = APIRouter(prefix="/v1/tenants/{tenant_id}/support-access/requests", tags=["admin"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]


def _service(runtime: Runtime) -> VisitService:
    if getattr(runtime, "support_visits", None) is None:
        raise not_found()
    return runtime.support_visits  # type: ignore[no-any-return]


@admin_router.post("", response_model=VisitRequestOut, status_code=201)
def request_visit(tenant_id: uuid.UUID, body: VisitRequestIn, principal: PrincipalDep, runtime: RuntimeDep) -> VisitRequestOut:
    return _guard(lambda: _service(runtime).request(principal.token, tenant_id, body))


@tenant_router.get("", response_model=OpenRequestsOut)
def open_requests(ctx: Owner, runtime: RuntimeDep) -> OpenRequestsOut:
    return _service(runtime).open_requests(ctx.principal.token, ctx.tenant.id)


@tenant_router.post("/{request_id}/allow", response_model=DecisionOut)
def allow(request_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep) -> DecisionOut:
    return _service(runtime).decide(ctx.principal.token, ctx.tenant.id, request_id, True)


@tenant_router.post("/{request_id}/decline", response_model=DecisionOut)
def decline(request_id: uuid.UUID, ctx: Owner, runtime: RuntimeDep) -> DecisionOut:
    return _service(runtime).decide(ctx.principal.token, ctx.tenant.id, request_id, False)
