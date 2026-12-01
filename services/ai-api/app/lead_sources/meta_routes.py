"""Connect with Facebook (docs/contracts/meta-lead-ads.md). Every route answers 404 while META_LEADS_CONNECT is off.

  POST /v1/tenants/{tenant_id}/lead-sources/meta/connect              Owner, Admin (the code when they turned the authenticator on): {authorize_url}; with JOBS on the body carries consent_confirmed
  GET  /v1/tenants/{tenant_id}/lead-sources/meta/pages                Owner, Admin: {items: [{id, name, selected}]}
  POST /v1/tenants/{tenant_id}/lead-sources/meta/pages/{page_id}/select   Owner, Admin (second factor as for connect): {id, name, selected}
  GET  /v1/integrations/meta-leads/callback                           PUBLIC (Facebook sends the browser): 303 to the web's Lead sources page with ?meta=connected|denied|missing_permission|expired|error

NOTE: no `from __future__ import annotations` here (the dependencies are attached to the endpoint signatures at registration time)."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import not_found
from app.lead_sources import consent_tick
from app.lead_sources.meta_connect import MetaLeadsService
from app.tenancy.models import Role
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.lead_sources.meta_routes")

member_router = APIRouter(prefix="/v1/tenants/{tenant_id}/lead-sources/meta", tags=["lead-sources"])
callback_router = APIRouter(prefix="/v1/integrations/meta-leads", tags=["lead-sources"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
ManagerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]
_NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"}


def meta_leads(runtime: Runtime) -> MetaLeadsService:
    service = runtime.lead_sources.meta_leads if runtime.lead_sources is not None else None
    if service is None:
        raise not_found()   # the flag is off: there is no such address
    return service  # type: ignore[no-any-return]


@member_router.post("/connect")
async def meta_connect(request: Request, ctx: ManagerStrong, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """Start connecting Facebook: the address of Facebook's own screen. With JOBS on the body must carry `consent_confirmed: true` (422 `consent_required`: nothing is started)."""
    import asyncio

    service = meta_leads(runtime)
    body: Any = None
    if runtime.jobs is not None:
        try:
            body = await request.json()
        except ValueError:
            body = None
    ticked = consent_tick.required(runtime, body)
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(service.connect, ctx.principal.token, ctx.tenant.id, consent_tick.TEXT_VERSION if ticked else None)


@member_router.get("/pages")
def meta_pages(ctx: Manager, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """The Facebook Pages to choose from, and which one is chosen."""
    response.headers["Cache-Control"] = "no-store"
    return meta_leads(runtime).pages(ctx.principal.token, ctx.tenant.id)


@member_router.post("/pages/{page_id}/select")
def meta_select(page_id: str, ctx: ManagerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    """Connect this Page: its new leads arrive by themselves. One Page per business, one business per Page."""
    return meta_leads(runtime).select(ctx.principal.token, ctx.tenant.id, ctx.principal.user_id, page_id)


@callback_router.get("/callback")
def meta_callback(request: Request, runtime: RuntimeDep) -> Response:
    """Facebook sends the browser back here. Never answers with data: a redirect to the web's Lead sources page."""
    service = meta_leads(runtime)
    q = request.query_params
    try:
        target = service.callback(q.get("code"), q.get("state"), q.get("error"))
    except TokenRejected:
        service.scheduler.invalidate()   # the shared worker sign-in is made again on the next request
        target = service.back(None, "error")
    except Exception as exc:   # noqa: BLE001 - the browser always lands on the web page; the log has a class name only
        logger.error("meta callback failed: %s", exc.__class__.__name__)
        target = service.back(None, "error")
    return RedirectResponse(target, status_code=303, headers=_NO_STORE)
