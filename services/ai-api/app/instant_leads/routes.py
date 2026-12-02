"""GET /v1/tenants/{tenant_id}/instant-leads/{summary,activity,queue}
(docs/contracts/instant-leads.md). Reads only; Owner, Admin and Sales.

NOTE: no `from __future__ import annotations` here (FastAPI reads the signatures at
registration time)."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response

from app.auth.deps import AnyMember, Runtime, TenantContext, get_runtime
from app.errors import ApiError
from app.instant_leads import service
from app.instant_leads.models import ActivityOut, CallState, QueueOut, SourceKey, SummaryOut
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/instant-leads", tags=["instant-leads"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Limit = Annotated[int, Query(ge=1, le=50)]
Cursor = Annotated[str | None, Query(max_length=200)]
logger = logging.getLogger("app.instant_leads")


def _parts(runtime: Runtime, ctx: TenantContext, response: Response) -> Any:
    if ctx.role == Role.VIEWER:
        raise ApiError(403, "forbidden", "You can't see this.")
    if runtime.instant_leads is None:
        raise ApiError(503, "instant_leads_unavailable", "This is not available right now.")
    response.headers["Cache-Control"] = "no-store"
    return runtime.instant_leads


def _source(source: SourceKey) -> str | None:
    return None if source == "all" else source


@router.get("/summary", response_model=SummaryOut)
def summary(ctx: AnyMember, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    parts = _parts(runtime, ctx, response)
    raw = parts.repo.summary(ctx.principal.token, ctx.tenant.id)
    cards = None
    if runtime.lead_sources is not None and ctx.role in (Role.OWNER, Role.ADMIN):
        try:
            cards = runtime.lead_sources.cards(ctx.principal.token, ctx.tenant.id)
        except Exception as exc:  # noqa: BLE001 - the tabs still show what arrived
            logger.warning("instant leads: the source cards could not be read (%s)",
                           exc.__class__.__name__)
    return service.summary(raw, cards, parts.calling)


@router.get("/activity", response_model=ActivityOut)
def activity(ctx: AnyMember, runtime: RuntimeDep, response: Response,
             source: SourceKey = "all", call: CallState | None = None,
             cursor: Cursor = None, limit: Limit = 25) -> dict[str, Any]:
    parts = _parts(runtime, ctx, response)
    at = service.read_cursor(cursor)
    rows = parts.repo.activity(ctx.principal.token, ctx.tenant.id, {
        "p_source": _source(source), "p_call": call, "p_limit": limit,
        "p_before_at": at[0] if at else None, "p_before_id": at[1] if at else None})
    return service.page(rows, limit, "received_at", _activity_row)


def _activity_row(row: dict[str, Any]) -> dict[str, Any]:
    """The contract has two kinds: `first` (this arrival made the lead) and `repeat` (a known person enquired again). The database holds three words for the second: `repeat` (an import) and `again` (a live source: 980500_repeat_enquiry);
    both are a repeat to the page (2 Dec 2026: 'again' was not in the model, the whole list answered 500)."""
    return {**row, "kind": "first" if row.get("kind") == "first" else "repeat"}


@router.get("/queue", response_model=QueueOut)
def queue(ctx: AnyMember, runtime: RuntimeDep, response: Response,
          source: SourceKey = "all", cursor: Cursor = None,
          limit: Limit = 25) -> dict[str, Any]:
    parts = _parts(runtime, ctx, response)
    at = service.read_cursor(cursor)
    rows = parts.repo.queue(ctx.principal.token, ctx.tenant.id, {
        "p_source": _source(source), "p_limit": limit,
        "p_after_at": at[0] if at else None, "p_after_id": at[1] if at else None})
    return service.page(rows, limit, "due_at",
                        lambda row: service.queue_item(row, parts.calling))
