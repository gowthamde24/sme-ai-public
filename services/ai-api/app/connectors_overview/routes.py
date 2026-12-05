"""GET /v1/tenants/{tenant_id}/connectors/overview (Owner or Admin): every connector of the three families in ONE answer (docs/contracts/connectors-v2.md).

  {items: [{id, group: "in"|"out"|"calendar", state, received_7d, reason, available}], unavailable: [group, ...]}

Read only; no new switch (a family whose own switch is off is simply not in the list). A family that fails to answer is named in `unavailable` and the rest still comes back, so the page always opens. A key, an address of a door or a token is never part of it.
NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import logging
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.connectors_overview import mapping
from app.tenancy.models import Role

logger = logging.getLogger("app.connectors_overview")
router = APIRouter(prefix="/v1/tenants/{tenant_id}/connectors", tags=["connectors"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]


class OverviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    group: str
    state: str
    received_7d: int | None
    reason: str | None
    available: bool


class OverviewOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[OverviewItem]
    unavailable: list[str]


def _lead_items(ctx: TenantContext, runtime: Runtime) -> list[dict[str, Any]]:
    service = getattr(runtime, "lead_sources", None)
    if service is None:
        return []
    return [mapping.lead_item(card) for card in service.cards(ctx.principal.token, ctx.tenant.id)]


def _crm_items(ctx: TenantContext, runtime: Runtime) -> list[dict[str, Any]]:
    service = getattr(runtime, "crm_push", None)
    if service is None or service.store is None:   # CRM_PUSH off: not in the list
        return []
    from app.crm_push.registry import ORDER, describe

    by_type = {str(c.get("type")): c for c in service.repo.connections_list(ctx.principal.token, ctx.tenant.id)}
    return [mapping.crm_item(describe(service.adapters[k], by_type.get(k))) for k in ORDER if k in service.adapters]


def _calendar_items(ctx: TenantContext, runtime: Runtime) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    google = getattr(runtime, "google_calendar", None)
    if google is not None:
        out.append(mapping.google_calendar_item(google.status(ctx.principal.token, ctx.tenant.id)))
    booking = getattr(runtime, "calendar_in", None)
    if booking is not None:
        out.extend(mapping.calendar_in_item(c) for c in booking.connections(ctx.principal.token, ctx.tenant.id).get("items", []))
    return out


FAMILIES: tuple[tuple[str, Callable[[TenantContext, Runtime], list[dict[str, Any]]]], ...] = (("in", _lead_items), ("out", _crm_items), ("calendar", _calendar_items))


@router.get("/overview", response_model=OverviewOut)
def overview(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    unavailable: list[str] = []
    for group, build in FAMILIES:
        try:
            items.extend(build(ctx, runtime))
        except Exception as exc:  # noqa: BLE001 - one family down must not close the page
            logger.warning("connectors overview: %s unavailable (%s)", group, exc.__class__.__name__)
            unavailable.append(group)
    return {"items": items, "unavailable": unavailable}
