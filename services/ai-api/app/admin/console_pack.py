# ruff: noqa: E501
"""Staff console P2-B "Correct the business type" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md): support changes a business's type (its pack) on the owner's request.
Behind ADMIN_ACTIONS like every console button. The DATABASE proves everything (staff owner or support, second factor, live session, the reason, the typed word PACK, a fresh authenticator code,
and the shop's own pack rules with the shop's own refusals) in public.admin_business_pack_set (migration 20261231998540); this file only shapes the request and maps the screens' word `other`
to the generic pack and back (app/workspace/other_type.py), exactly as the shop's own PUT /v1/tenants/{t}/pack does.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

from typing import Any

from fastapi import APIRouter
from pydantic import Field

from app.admin.plus import ActionIn, RuntimeDep, Tenant, _actions, _guard, _reason
from app.auth.deps import PrincipalDep
from app.workspace.other_type import internal_code, public_id


class PackFixIn(ActionIn):
    """Owner or support; a reason; confirm = PACK; a fresh authenticator code. `pack` is the business type's id as the screens know it (`other` for the generic one)."""
    pack: str = Field(pattern=r"^[a-z][a-z0-9_]{1,30}$")


def pack_answer(row: dict[str, Any]) -> dict[str, Any]:
    """The database's answer with the screens' ids: {changed, pack, from, version}."""
    return {"changed": bool(row.get("changed")), "pack": public_id(str(row.get("pack") or "")), "from": public_id(str(row.get("from") or "")), "version": row.get("version")}


router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])


@router.post("/businesses/{tenant_id}/pack")
def pack_fix(tenant_id: Tenant, body: PackFixIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Change the business's type (owner or support, a reason, PACK, a fresh code). Adds the new type's fields and removes nothing, as the shop's own change; the same type again changes nothing.
    The shop's activity log shows that support corrected the business type."""
    service = _actions(runtime)   # the console's one repository (the same data-layer client and error map as every other button)
    args = {"p_tenant_id": str(tenant_id), "p_pack": internal_code(body.pack), **_reason(body), "p_confirm": body.confirm}
    return pack_answer(_guard(lambda: service._repo.call(principal.token, "admin_business_pack_set", args)))
