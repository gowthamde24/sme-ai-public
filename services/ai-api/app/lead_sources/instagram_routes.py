"""Connect Instagram (docs/contracts/instagram-dm.md). Every route answers 404 while INSTAGRAM_CONNECT is off, and to a workspace META_CONNECT_TENANTS does not name. Meta's webhook, removal and
data-deletion calls are the app's own, at the addresses of meta_routes.py.

  GET  /v1/tenants/{tenant_id}/instagram                                   Owner, Admin: {state, account, problem, last_message_at, conversations_7d}
  POST /v1/tenants/{tenant_id}/instagram/connect                           Owner, Admin (second factor when on): body {consent: true} -> {authorize_url}
  GET  /v1/tenants/{tenant_id}/instagram/accounts                          Owner, Admin: {items: [{id, name, selected}]}
  POST /v1/tenants/{tenant_id}/instagram/accounts/{id}/select              Owner, Admin (second factor when on): the GET "" answer
  POST /v1/tenants/{tenant_id}/instagram/disconnect                        Owner, Admin: the GET "" answer
  POST /v1/tenants/{tenant_id}/instagram/conversations/{lead_id}/reply     Owner, Admin, Sales: {text, key} -> {reply_id, status, failure}
  POST /v1/integrations/instagram/finish                                   signed in (who started the sign-in): {state, code, error} -> {tenant_id, result}

NOTE: no `from __future__ import annotations` here (the dependencies are attached to the endpoint signatures at registration time)."""

import asyncio
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import Runtime, TenantContext, get_principal, get_runtime, require_tenant_role
from app.auth.jwt import Principal
from app.errors import ApiError, not_found
from app.lead_sources.instagram_connect import InstagramService
from app.tenancy.models import Role
from app.tenancy.repository import TokenRejected

member_router = APIRouter(prefix="/v1/tenants/{tenant_id}/instagram", tags=["lead-sources"])
callback_router = APIRouter(prefix="/v1/integrations/instagram", tags=["lead-sources"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
ManagerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]
SalesPlus = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]


def instagram(runtime: Runtime) -> InstagramService:
    meta = runtime.lead_sources.meta_leads if runtime.lead_sources is not None else None
    service = getattr(meta, "instagram", None)
    if service is None:
        raise not_found()   # the flag is off: there is no such address
    return service  # type: ignore[no-any-return]


def instagram_here(runtime: Runtime, tenant_id: uuid.UUID) -> InstagramService:
    service = instagram(runtime)
    if not service.allows(tenant_id):
        raise not_found()
    return service


class AccountOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str


class StatusOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["not_connected", "connected", "needs_attention"]
    account: AccountOut | None
    problem: Literal["permission_removed", "expired", "not_professional", "messages_access_off"] | None
    last_message_at: str | None
    conversations_7d: int


@member_router.get("", response_model=StatusOut)
def status(ctx: Manager, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return instagram_here(runtime, ctx.tenant.id).status(ctx.principal.token, ctx.tenant.id)


@member_router.post("/connect")
async def connect(request: Request, ctx: ManagerStrong, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """The address of Meta's own sign-in screen. The body must carry `consent: true` (422 `instagram_consent_required`: nothing is started)."""
    service = instagram_here(runtime, ctx.tenant.id)
    try:
        body: Any = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict) or body.get("consent") is not True:
        raise ApiError(422, "instagram_consent_required", "Tick the box to say you agree before you connect.")
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(service.connect, ctx.principal.token, ctx.tenant.id)


@member_router.get("/accounts")
def accounts(ctx: Manager, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return instagram_here(runtime, ctx.tenant.id).accounts(ctx.principal.token, ctx.tenant.id, ctx.principal.user_id)


@member_router.post("/accounts/{account_id}/select", response_model=StatusOut)
def select(account_id: str, ctx: ManagerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    return instagram_here(runtime, ctx.tenant.id).select(ctx.principal.token, ctx.tenant.id, ctx.principal.user_id, account_id)


@member_router.post("/disconnect", response_model=StatusOut)
def disconnect(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = instagram(runtime)
    if not service.allows(ctx.tenant.id) and not service.holds(ctx.principal.token, ctx.tenant.id):
        raise not_found()   # off the list and holding nothing: as if the feature did not exist. A workspace that holds a connection can always give it up
    return service.disconnect(ctx.principal.token, ctx.tenant.id)


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, Field(min_length=1, max_length=2000)]
    key: uuid.UUID   # made by the screen once per message: pressing Send again with it never sends twice


class ReplyOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply_id: uuid.UUID
    status: Literal["sending", "sent", "failed", "unknown"]
    failure: str | None


@member_router.post("/conversations/{lead_id}/reply", response_model=ReplyOut)
def reply(lead_id: uuid.UUID, body: ReplyIn, ctx: SalesPlus, runtime: RuntimeDep) -> dict[str, Any]:
    """A person's own reply, within 24 hours of the customer's last Instagram message."""
    return instagram_here(runtime, ctx.tenant.id).reply(ctx.principal.token, ctx.tenant.id, lead_id, body.text, body.key)


class FinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Annotated[str, Field(max_length=2000)]
    code: Annotated[str | None, Field(max_length=2000)] = None
    error: Annotated[str | None, Field(max_length=300)] = None


class FinishOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: uuid.UUID | None
    result: Literal["connected", "denied", "missing_permission", "not_professional", "expired", "error"]


@callback_router.post("/finish", response_model=FinishOut)
def finish(body: FinishIn, runtime: RuntimeDep, principal: Annotated[Principal, Depends(get_principal)], response: Response) -> dict[str, Any]:
    service = instagram(runtime)
    response.headers["Cache-Control"] = "no-store"
    try:
        tenant_id, result = service.finish(principal.user_id, body.code, body.state, body.error)
    except TokenRejected:
        service.scheduler.invalidate()
        return {"tenant_id": None, "result": "error"}
    return {"tenant_id": tenant_id, "result": result}
