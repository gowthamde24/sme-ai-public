# ruff: noqa: E501
"""Staff console P2-C "Platform defaults" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md): which plan a NEW workspace starts on, a settings row (signup.settings.new_tenant_plan) instead of
DDL in the operator's terminal. Behind ADMIN_ACTIONS like every console button. The DATABASE proves everything (staff owner only for the switch, the typed word PLAN, a reason, the step-up, an
EXISTING OFFERED plan) in migration 20261231998550; this file only shapes the request.
The switch never creates or changes a price, an allowance or a balance: it chooses between plans that exist. Which plan new sign-ups get can still be a pricing decision: the owner's.
The site's sample calls are not here: they are a manifest file next to the web, not database rows.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

from typing import Any

from fastapi import APIRouter
from pydantic import Field

from app.admin.plus import ActionIn, RuntimeDep, _actions, _guard, _reason
from app.auth.deps import PrincipalDep


class SignupPlanIn(ActionIn):
    """The plan new workspaces start on. Owner; confirm = PLAN; fresh code. Only an existing offered plan (the database checks; an unknown one answers 404)."""
    plan: str = Field(pattern=r"^[a-z][a-z0-9_]{1,30}$")


router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])


@router.get("/platform/signup-plan")
def signup_plan(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """{plan, offered}: the plan a new workspace starts on today and the plans it may be switched to. Owner, support or finance; no log row."""
    service = _actions(runtime)   # the console's one repository (the same data-layer client and error map as every other button)
    return _guard(lambda: service._repo.call(principal.token, "admin_signup_default_plan_get", {}))


@router.post("/platform/signup-plan")
def signup_plan_set(body: SignupPlanIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Switch the plan NEW workspaces start on (existing workspaces keep theirs). Owner; confirm = PLAN; fresh code; one staff-log row. Never a price. Answers {plan, from}."""
    service = _actions(runtime)
    args = {"p_plan": body.plan, **_reason(body), "p_confirm": body.confirm}
    return _guard(lambda: service._repo.call(principal.token, "admin_signup_default_plan_set", args))
