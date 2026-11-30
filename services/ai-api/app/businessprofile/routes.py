"""The business profile under /v1/tenants/{tenant_id} (job CA, ADR 0081): the shop's own GSTIN.

  GET /business-profile    every member
  PUT /business-profile/billing   Owner or Admin, second factor: the details printed on invoices (legal name, address, city, state code, PIN); every field is required in the body, null clears it
  PUT /business-profile    Owner or Admin, second factor. `{"gstin": "27AAPFU0939F1ZV"}` sets it (spaces, dashes and lower case are forgiven), `{"gstin": null}` clears it

A number that is not a well-formed GSTIN (state code, PAN shape, check character) is a 422; the database checks it again. Well-formed is all that is checked: it does not say the business is registered or active.

NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from app import gstin as gstin_module
from app.auth.deps import AnyMember, Runtime, TenantContext, get_runtime, require_tenant_role
from app.businessprofile.repository import BusinessProfileRepository
from app.crm.models import Gstin
from app.errors import ApiError
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["business"])

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdminStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]


class BusinessProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gstin: Gstin | None  # required: an empty body must not clear it by accident


class BillingDetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legal_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)] | None
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)] | None
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)] | None
    state_code: Annotated[str, StringConstraints(pattern=r"^(0[1-9]|[12][0-9]|3[0-8]|97|99)$")] | None   # the GST state code, two digits
    pin: Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{5}$")] | None


class BusinessProfileOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gstin: str | None
    # the state or territory the number's first two digits name (null when there is no number)
    state: str | None
    # the billing details printed on invoices (null until entered)
    legal_name: str | None = None
    address: str | None = None
    city: str | None = None
    state_code: str | None = None
    billing_state: str | None = None   # the name of that state
    pin: str | None = None


def _out(gstin: str | None, row: dict[str, Any] | None = None) -> BusinessProfileOut:
    r = row or {}
    code = r.get("billing_state_code") if isinstance(r.get("billing_state_code"), str) else None
    return BusinessProfileOut(
        gstin=gstin, state=gstin_module.state_of(gstin) if gstin else None, legal_name=r.get("legal_name"), address=r.get("billing_address"), city=r.get("billing_city"),
        state_code=code, billing_state=gstin_module.STATE_NAMES.get(code) if code else None, pin=r.get("billing_pin"),
    )


def require_billing_state(runtime: Runtime, token: str, tenant_id: uuid.UUID) -> None:
    """Before a payment STARTS: the buyer's state must be known (the GSTIN's, else the one chosen in Business billing details), because it decides the tax on the invoice, and an issued invoice is never changed.
    Never asked of a payment already made. An unreadable profile stops the payment (nothing has been charged)."""
    if runtime.business_profile is None:
        return
    row = runtime.business_profile.get(token, tenant_id) or {}
    if not (row.get("gstin") or row.get("billing_state_code")):
        raise ApiError(409, "billing_state_required", "Before you pay, choose your state in Business billing details (or add your GSTIN). It decides the GST on your invoice.")


def _repo(runtime: Runtime) -> BusinessProfileRepository:
    if runtime.business_profile is None:
        raise ApiError(503, "business_profile_unavailable", "The business profile is not available right now.")
    return runtime.business_profile


@router.get("/business-profile", response_model=BusinessProfileOut)
def get_profile(ctx: AnyMember, runtime: RuntimeDep) -> BusinessProfileOut:
    row = _repo(runtime).get(ctx.principal.token, ctx.tenant.id)
    return _out(row.get("gstin"), row)


@router.put("/business-profile", response_model=BusinessProfileOut)
def put_profile(body: BusinessProfileIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> BusinessProfileOut:
    done = _repo(runtime).set_gstin(ctx.principal.token, ctx.tenant.id, body.gstin)
    return _out(done.get("gstin"), _repo(runtime).get(ctx.principal.token, ctx.tenant.id))


@router.put("/business-profile/billing", response_model=BusinessProfileOut)
def put_billing(body: BillingDetailsIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> BusinessProfileOut:
    _repo(runtime).set_billing(ctx.principal.token, ctx.tenant.id, {"legal_name": body.legal_name, "address": body.address, "city": body.city, "state_code": body.state_code, "pin": body.pin})
    row = _repo(runtime).get(ctx.principal.token, ctx.tenant.id)
    return _out(row.get("gstin"), row)


__all__ = ["router"]
