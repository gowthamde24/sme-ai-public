# ruff: noqa: E501
"""Staff console P1 PR-6 "Pause what floods" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md): staff PAUSE one thing of a business that floods (a lead source, a Google Sheet link, the
leads sent to a CRM, a webhook, a campaign, a calling list, a standing rule, a plan). Owner or support, with a reason; staff never resume: the shop resumes with its own button.
Behind ADMIN_ACTIONS like the other buttons (off = 404). The DATABASE (public.admin_pause) proves the staff row, the role, the second factor, the session and the reason, writes exactly what the
shop's own pause writes and one staff-log row the shop sees; this file only shapes the request. The list of what can be paused (ids and states only) is read under the reason grant.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query

from app.admin.plus import ActionIn, AdminPlusService, _actions, _guard, _reason
from app.auth.deps import PrincipalDep, Runtime, get_runtime

PauseKind = Literal["lead_source", "sheet_link", "crm_push", "webhook", "campaign", "outreach_batch", "outreach_rule", "task"]


class PauseIn(ActionIn):
    """`id` is the row's id in the business (for crm_push: the CRM connection's id). No typed confirmation: a pause is undone by the shop in one press."""
    kind: PauseKind
    id: uuid.UUID


def pause(service: AdminPlusService, token: str, tenant_id: uuid.UUID, b: PauseIn) -> dict[str, Any]:
    return service._repo.call(token, "admin_pause", {"p_tenant_id": str(tenant_id), "p_kind": b.kind, "p_id": str(b.id), **_reason(b)})


def pausable(service: AdminPlusService, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
    return service._repo.call(token, "admin_business_pausable", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)})


router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


@router.post("/businesses/{tenant_id}/pause")
def pause_route(tenant_id: Annotated[uuid.UUID, Path()], body: PauseIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Pause one thing of this business that floods (owner or support, a reason). The shop sees it in its activity and resumes it itself. A row of another business: 404; a row that cannot be
    paused now (a campaign or plan not approved or running, a calling list not running, a rule already off): 422."""
    service = _actions(runtime)
    return _guard(lambda: pause(service, principal.token, tenant_id, body))


@router.get("/businesses/{tenant_id}/pausable")
def pausable_route(tenant_id: Annotated[uuid.UUID, Path()], access_id: Annotated[uuid.UUID, Query()], principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """What can be paused in this business, for the pause buttons: per kind, at most 50 rows newest first, ids and states only (never a name, label, address, secret or phone number). Under the
    15-minute reason grant (owner or support); one read row the shop does not see."""
    service = _actions(runtime)
    return _guard(lambda: pausable(service, principal.token, tenant_id, access_id))
