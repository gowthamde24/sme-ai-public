"""GET /v1/tenants/{tenant_id}/customers/{lead_id}/timeline?before=&limit=&kinds=   any member   one customer's calls, messages, quotes, visits, orders, follow-ups and outcomes, newest first
(app v4, part 3; docs/contracts/customer-timeline.md). The database function public.customer_timeline is SECURITY INVOKER: the member's own row-level security decides every row.
NOTE: no `from __future__ import annotations` (FastAPI)."""

# ruff: noqa: E501

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app import paging
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError
from app.rpc_base import RpcClient
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["customers"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Member = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER))]

KINDS = frozenset({"call", "message_in", "arrival", "message_out", "quote", "visit", "order", "follow_up", "outcome"})


class PostgrestTimeline:
    def __init__(self, rest_url: str, anon_key: str) -> None:
        self._rpc = RpcClient(rest_url, anon_key, timeout=8.0)

    def timeline(self, token: str, tenant_id: Any, lead_id: uuid.UUID, before: datetime | None, limit: int, kinds: list[str] | None = None) -> list[dict[str, Any]]:
        only = {"p_kinds": kinds} if kinds else {}   # sent only when asked for: a database of before migration 20261231998852 does not know it
        out = self._rpc.call(token, "customer_timeline", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_before": before.isoformat() if before else None, "p_limit": limit, **only})
        return [dict(x) for x in out] if isinstance(out, list) else []


@router.get("/customers/{lead_id}/timeline")
def customer_timeline(ctx: Member, runtime: RuntimeDep, lead_id: uuid.UUID, before: datetime | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 50, kinds: Annotated[str | None, Query(max_length=200)] = None) -> dict[str, Any]:
    """{items: [{kind, at, text, target: {type, id}, detail}], next_before}: `next_before` is the `at` to pass as `before` for the next (older) page; null when this page is the last.
    `kinds`: a comma list (call,visit,...); without it every kind."""
    repo = getattr(runtime, "timeline", None)
    if repo is None:
        raise ApiError(503, "timeline_unavailable", "The timeline is not available right now.")
    only = [k.strip() for k in kinds.split(",")] if kinds is not None else []
    if kinds is not None and any(k not in KINDS for k in only):
        raise ApiError(422, "invalid_kinds", "That kind of history does not exist.")
    asked = {"kinds": sorted(set(only))} if only else {}
    items = repo.timeline(ctx.principal.token, ctx.tenant.id, lead_id, before, paging.ask(limit, 100), **asked)
    items, more = paging.cut(items, limit, 100)
    return {"items": items, "next_before": items[-1]["at"] if items and more else None}
