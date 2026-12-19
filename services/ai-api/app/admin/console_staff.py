# ruff: noqa: E501
"""Staff console P1, PR-11 "Staff and the log" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md; migration 20261231998500). Behind ADMIN_ACTIONS (off = 404), like app/admin/plus.py:

  POST /v1/admin/staff/{staff_id}/role    owner; confirm = the person's name; a fresh code. role support | finance | viewer; never the owner, never yourself; their console sessions end.

The DATABASE proves the staff row, role, second factor, session, reason and the typed name, and writes the staff-log row (`staff_role`). The audit filters and the CSV are in app/admin/routes.py.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path

from app.admin.plus import ActionIn, _actions, _guard, _reason
from app.auth.deps import PrincipalDep, Runtime, get_runtime

router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


class StaffRoleIn(ActionIn):
    role: Literal["support", "finance", "viewer"]


@router.post("/staff/{staff_id}/role")
def staff_role(staff_id: Annotated[uuid.UUID, Path()], body: StaffRoleIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Change a staff member's role (owner; confirm = the person's name; fresh code). 409 last_owner for the owner's row, 409 not_allowed_target for yourself or a removed member, 409 already."""
    service = _actions(runtime)
    return _guard(lambda: service._repo.call(principal.token, "admin_staff_role_set", {"p_staff_id": str(staff_id), "p_role": body.role, **_reason(body), "p_confirm": body.confirm}))
