# ruff: noqa: E501
"""Staff console P2-A "More views of a business" (19 Dec 2026): one read-only staff read of a business's extra tabs (voices, pronunciations, AI Team job facts, employees, knowledge
counts, imports, exports, marketing consent counts, web-push, the live take-over switch). Behind ADMIN_ACTIONS like the P1 reads (off = 404). The DATABASE (public.admin_business_more)
proves the staff row, the role (owner or support), the second factor, the session and the 15-minute profile grant (none: 403 access_required), and writes one read row the shop does not
see; this file only shapes the request. Closed words, ids, counts and dates only: never an e-mail address, a phone number or a person's name.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.admin.plus import AdminPlusService, _actions, _guard
from app.auth.deps import PrincipalDep, Runtime, get_runtime


def more(service: AdminPlusService, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
    return service._repo.call(token, "admin_business_more", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)})


router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


@router.get("/businesses/{tenant_id}/more")
def more_route(tenant_id: Annotated[uuid.UUID, Path()], access_id: Annotated[uuid.UUID, Query()], principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """More views of this business, read-only: {voices, pronunciations, jobs, employees, knowledge, imports, exports, marketing_consent, push, live_takeover}. Lists newest first, at most 50
    (people 200; imports and exports 20). Under the 15-minute reason grant (owner or support); one read row the shop does not see."""
    service = _actions(runtime)
    return _guard(lambda: more(service, principal.token, tenant_id, access_id))
