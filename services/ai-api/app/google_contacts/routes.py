"""Google Contacts import (docs/contracts/google-contacts.md). OFF unless GOOGLE_CONTACTS_IMPORT=on (every route answers 404).

  POST /v1/tenants/{t}/integrations/google-contacts/start   Owner or Admin: {authorize_url, expires_at} (open it in the browser)
  POST /v1/tenants/{t}/integrations/google-contacts/pull    Owner or Admin, the same person: {ticket} -> {kind: "vcard", text, contacts_read, contacts_kept, truncated}: the text goes to POST lead-imports
  GET  /v1/integrations/google-contacts/callback            PUBLIC (Google sends the browser): 303 to the web with ?google_contacts=<result>&ticket=<id>

NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import not_found
from app.google_contacts.service import GoogleContactsService
from app.tenancy.models import Role

logger = logging.getLogger("app.google_contacts")
member_router = APIRouter(prefix="/v1/tenants/{tenant_id}/integrations/google-contacts", tags=["google-contacts"])
public_router = APIRouter(prefix="/v1/integrations/google-contacts", tags=["google-contacts"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]


class PullIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ticket: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


def _service(runtime: Runtime) -> GoogleContactsService:
    service = getattr(runtime, "google_contacts", None)
    if service is None:   # GOOGLE_CONTACTS_IMPORT=off, or the pieces it needs are missing: as if it were not there
        raise not_found()
    return service  # type: ignore[no-any-return]


@member_router.post("/start")
def google_contacts_start(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    return _service(runtime).start(ctx.tenant.id, ctx.principal.user_id)


@member_router.post("/pull")
def google_contacts_pull(body: PullIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    return _service(runtime).pull(ctx.tenant.id, ctx.principal.user_id, body.ticket)


@public_router.get("/callback")
def google_contacts_callback(request: Request, runtime: RuntimeDep) -> RedirectResponse:
    service = getattr(runtime, "google_contacts", None)
    if service is None:
        raise not_found()
    params = {k: v for k, v in request.query_params.items() if k in ("code", "state", "error") and len(v) <= 600}
    return RedirectResponse(service.callback(params), status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
