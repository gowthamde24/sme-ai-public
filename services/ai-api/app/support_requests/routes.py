"""POST /v1/tenants/{t}/support/requests {tool, note?} and GET: the "Have us set it up" button on a connector card. Owner or Admin. Off unless SUPPORT_REQUESTS=on (then every route answers 404).

  POST -> 201 {request: {id, tool, state: "open", created_at}}; 200 {request, exists: true} when that tool already has an open request (nothing new is made); 429 when five were made in the last hour;
          422 sensitive_field_refused when the note shows an ID or card number or a health word (the same closed refusal as the live-leads notes; the value is never echoed)
  GET  -> {items: [{id, tool, state: open|done, created_at, closed_at}]} the workspace's requests, newest first (no note, no contact data)

Nothing is sent from here: no e-mail, no message. The request is a ticket in the admin queue our staff already work from (channel `app`); the shop's phone is read from the workspace when staff open it.
NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.developer_api.live import sensitive_fields
from app.errors import ApiError, not_found
from app.support_requests.service import TOOLS, SupportRequests
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/support", tags=["support"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
Tool = Literal[TOOLS]  # type: ignore[valid-type]


class RequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Tool
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


def _service(runtime: Runtime) -> SupportRequests:
    service = getattr(runtime, "support_requests", None)
    if service is None:   # SUPPORT_REQUESTS=off: as if it were not there
        raise not_found()
    return service  # type: ignore[no-any-return]


@router.post("/requests", status_code=201)
def create_request(body: RequestIn, ctx: Manager, runtime: RuntimeDep) -> Any:
    service = _service(runtime)
    note = (body.note or "").strip() or None
    if note is not None and sensitive_fields({"notes": note}):
        raise ApiError(422, "sensitive_field_refused", "Please leave out ID numbers, card numbers and health details. Say what you need in plain words.", extra={"fields": ["note"]})
    if not service.window.allow(str(ctx.tenant.id)):
        raise ApiError(429, "rate_limited", "You have asked a few times in the last hour. We have your requests: please wait a little before asking again.", retry_after=3600)
    got = service.repo.create(ctx.principal.token, ctx.tenant.id, body.tool, note)
    status = got.get("status")
    if status == "rate":
        raise ApiError(429, "rate_limited", "You have asked a few times in the last hour. We have your requests: please wait a little before asking again.", retry_after=3600)
    if status not in ("created", "exists") or "id" not in got:
        raise ApiError(503, "support_requests_unavailable", "We could not take your request just now. Please try again in a minute.", retry_after=60)
    out = {"id": str(got["id"]), "tool": str(got.get("tool", body.tool)), "state": "open", "created_at": got.get("created_at")}
    return JSONResponse({"request": out, "exists": True}, status_code=200) if status == "exists" else JSONResponse({"request": out}, status_code=201)


@router.get("/requests")
def list_requests(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    return {"items": _service(runtime).repo.list(ctx.principal.token, ctx.tenant.id)}


_ = uuid
