"""GET /v1/tenants/{tenant_id}/search?q=&limit=   any member   leads, customers, calls, chats, quotes, orders, items (what you sell), campaigns and (school pack) pupils' records that match, `limit` a kind, 5 by default (docs/contracts/search.md)

The database function public.workspace_search is SECURITY INVOKER: the person's own row-level security decides every row. NOTE: no `from __future__ import annotations` (FastAPI)."""

# ruff: noqa: E501

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError
from app.integrations.ratelimit import SlidingWindow as SlidingWindow
from app.rpc_base import RpcClient
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["search"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Member = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER))]


class PostgrestSearch:
    def __init__(self, rest_url: str, anon_key: str) -> None:
        self._rpc = RpcClient(rest_url, anon_key, timeout=5.0)

    def search(self, token: str, tenant_id: Any, q: str, limit: int = 5) -> dict[str, Any]:
        return self._rpc.object(token, "workspace_search", {"p_tenant_id": str(tenant_id), "p_q": q, "p_limit": limit})


# where the web opens each kind (under /app/tenants/<tenant>); route by kind + id, never by the text
PATHS = {"lead": "leads", "customer": "companies", "call": "calls", "chat": "chats", "quote": "quotes", "order": "orders", "item": "catalogue", "campaign": "campaigns"}   # the school pack's kind is left out on purpose: the child-data guard keeps its words inside the education doors, so that item has no path (route by kind + id)
PER_MINUTE = 60   # a person typing into the palette sends a few a second at most; the sign-in allowance of the whole API is far higher
_window = SlidingWindow(PER_MINUTE, 60.0)


def decorate(tenant_id: Any, data: dict[str, Any]) -> dict[str, Any]:
    """Each item says what it is (`kind`), its second line (`subtitle`, the same words as `sub`) and the web path that opens it (null for a kind the web has no page for)."""
    groups = []
    for g in data.get("groups") or []:
        kind = str(g.get("kind"))
        base = PATHS.get(kind)
        items = [{**i, "kind": kind, "subtitle": i.get("sub"), "path": f"/app/tenants/{tenant_id}/{base}/{i['id']}" if base and i.get("id") else None} for i in g.get("items") or []]
        groups.append({"kind": kind, "items": items})
    return {"q": data.get("q"), "groups": groups}


@router.get("/search")
def search(ctx: Member, runtime: RuntimeDep, q: Annotated[str, Query(max_length=400)] = "", limit: Annotated[int, Query(ge=1, le=10)] = 5) -> dict[str, Any]:
    text = q.strip()
    if not 2 <= len(text) <= 80:   # the one validation shape: the field is named, the value never echoed
        raise ApiError(422, "validation_error", "Type 2 to 80 letters.", extra={"fields": ["q"]})
    repo = getattr(runtime, "search", None)
    if repo is None:
        raise ApiError(503, "search_unavailable", "Search is not available right now.")
    key = f"{ctx.tenant.id}:{ctx.principal.user_id}"
    if not _window.allow(key):
        raise ApiError(429, "rate_limited", "Too many searches. Wait a moment.", retry_after=int(_window.retry_after(key)) or 1)
    return decorate(ctx.tenant.id, dict(repo.search(ctx.principal.token, ctx.tenant.id, text, limit)))
