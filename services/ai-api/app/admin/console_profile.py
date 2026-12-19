# ruff: noqa: E501
"""Staff console P1, PR-9 "Correct the profile" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md): support corrects a business's name, town, GSTIN and billing details on the owner's request.
Behind ADMIN_ACTIONS like every console button. The DATABASE proves everything (staff row and role, second factor, live session, the reason, the closed keys, the shop's own checks of each field) in
public.admin_profile_fix (migration 20261231998480); this file only shapes the request. Only the fields SENT change. The business type (pack) is not here (P2).
The prefill read (P1 follow-up, migration 20261231998520): GET .../billing-details gives the current GSTIN and the five billing fields, under the business access with a reason, so the form starts filled.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

from typing import Any

from fastapi import APIRouter
from pydantic import Field, model_validator

from app.admin.plus import Access, ReasonCode, RuntimeDep, Tenant, _actions, _guard, _In
from app.auth.deps import PrincipalDep


class BillingIn(_In):
    """The billing details printed on the business's invoices: all five at once, as the shop's own form sends them (null clears one)."""
    legal_name: str | None = Field(max_length=200)
    address: str | None = Field(max_length=300)
    city: str | None = Field(max_length=80)
    state_code: str | None = Field(pattern=r"^(0[1-9]|[12][0-9]|3[0-8]|97|99)$")
    pin: str | None = Field(max_length=10)


class ProfileFixIn(_In):
    """Owner or support; a reason; at least one of name, city, gstin, billing. `city` and `gstin` may be sent as null to clear them; `name` may not."""
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    gstin: str | None = Field(default=None, max_length=20)
    billing: BillingIn | None = None

    @model_validator(mode="after")
    def _something(self) -> "ProfileFixIn":
        sent = self.model_fields_set & {"name", "city", "gstin", "billing"}
        if not sent:
            raise ValueError("send at least one of name, city, gstin, billing")
        if "name" in sent and self.name is None:
            raise ValueError("a business always has a name")
        if "billing" in sent and self.billing is None:
            raise ValueError("billing is all five fields")
        return self


def profile_patch(b: ProfileFixIn) -> dict[str, Any]:
    """Only the keys that were sent, in the database's own words."""
    patch: dict[str, Any] = {}
    for key in ("name", "city", "gstin"):
        if key in b.model_fields_set:
            patch[key] = getattr(b, key)
    if "billing" in b.model_fields_set and b.billing is not None:
        patch["billing"] = b.billing.model_dump()
    return patch


router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])


@router.post("/businesses/{tenant_id}/profile")
def profile_fix(tenant_id: Tenant, body: ProfileFixIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Correct the business's name, town, GSTIN or billing details (owner or support, a reason). The shop's own checks apply; the shop's activity log shows which fields were corrected, never the values."""
    service = _actions(runtime)   # the console's one repository (the same data-layer client and error map as every other button)
    args = {"p_tenant_id": str(tenant_id), "p_patch": profile_patch(body), "p_reason_code": body.reason_code, "p_reason_text": body.reason_text}
    return _guard(lambda: service._repo.call(principal.token, "admin_profile_fix", args))



@router.get("/businesses/{tenant_id}/billing-details")
def billing_details(tenant_id: Tenant, access_id: Access, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The business's current GSTIN and billing details, `{gstin, billing: {legal_name, address, city, state_code, pin}}` (null where not set), to prefill the profile fix. Owner or support, under the business
    access with a reason (`403 access_required` without one); one staff-log read row the shop does not see."""
    service = _actions(runtime)
    return _guard(lambda: service._repo.call(principal.token, "admin_business_billing_details", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)}))
