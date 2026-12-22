# ruff: noqa: E501
"""Staff console P1, PR-10 "Platform settings in the console" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md): the terms gate, the two billing switches and a plan's allowances, which were
SQL in the operator's terminal until now. Behind ADMIN_ACTIONS like every console button. The staff OWNER only, a typed word, a reason and the step-up: the DATABASE proves all of it (migration 20261231998490);
this file only shapes the request. Prices stay view-only (GET /v1/admin/platform/settings).
billing_enforced and lapse_erasure stay OFF by the owner's settled decision: the tool exists, and changing either is the OWNER'S typed decision (money and data deletion).
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import Field

from app.admin.plus import ActionIn, RuntimeDep, _actions, _guard, _reason
from app.auth.deps import PrincipalDep


class TermsIn(ActionIn):
    """The terms gate for a new workspace. Owner; confirm = TERMS; fresh code."""
    enabled: bool


class BillingSwitchIn(ActionIn):
    """billing_enforced or lapse_erasure. Owner; confirm = the key in capitals (BILLING_ENFORCED, LAPSE_ERASURE); fresh code. Changing either is the owner's typed decision."""
    key: Literal["billing_enforced", "lapse_erasure"]
    enabled: bool


class PlanAllowanceIn(ActionIn):
    """A plan's allowances (billing.plan_overrides; today the early-access plan). Owner; confirm = ALLOWANCE; fresh code. The bounds are the table's own."""
    plan: str = Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")
    call_minutes: int = Field(ge=0, le=100000)
    messages: int = Field(ge=0, le=1000000)


router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])


def _call(runtime: Any, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
    service = _actions(runtime)   # the console's one repository (the same data-layer client and error map as every other button)
    return _guard(lambda: service._repo.call(token, function, args))


@router.post("/settings/terms")
def terms(body: TermsIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Require (or stop requiring) the terms record for a new workspace, for the WHOLE platform (was SQL only). Owner; confirm = TERMS; fresh code; one staff-log row."""
    return _call(runtime, principal.token, "admin_terms_required_set", {"p_enabled": body.enabled, **_reason(body), "p_confirm": body.confirm})


@router.post("/settings/billing-switch")
def billing_switch(body: BillingSwitchIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """billing_enforced or lapse_erasure on or off, for the WHOLE platform (was SQL only). Both are OFF by the owner's decision; changing either is the owner's typed decision.
    Owner; confirm = BILLING_ENFORCED / LAPSE_ERASURE; fresh code; one staff-log row."""
    return _call(runtime, principal.token, "admin_billing_switch_set", {"p_key": body.key, "p_enabled": body.enabled, **_reason(body), "p_confirm": body.confirm})


@router.post("/settings/plan-allowance")
def plan_allowance(body: PlanAllowanceIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """A plan's call minutes and messages a month (was SQL only). Owner; confirm = ALLOWANCE; fresh code; one staff-log row. 404 for a plan with no allowance row."""
    return _call(runtime, principal.token, "admin_plan_allowance_set", {"p_plan": body.plan, "p_call_minutes": body.call_minutes, "p_messages": body.messages, **_reason(body), "p_confirm": body.confirm})
