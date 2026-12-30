from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.auth.deps import AnyMember, OwnerOrAdmin, PrincipalDep, RuntimeDep
from app.errors import ApiError
from app.hardening import side_reads
from app.integrations.routes_policy import record_acceptance
from app.tenancy.models import (
    AccountSetupIn,
    AccountSetupOut,
    AccountSetupResultOut,
    AuditEventListOut,
    CreateTenantIn,
    MemberListOut,
    MeOut,
    Role,
    TenantDetailOut,
    TenantWithPlanOut,
)
from app.workspace.other_type import OTHER_ID, internal_code

router = APIRouter(prefix="/v1", tags=["tenancy"])


@router.get("/me", response_model=MeOut)
def get_me(principal: PrincipalDep, runtime: RuntimeDep) -> MeOut:
    return runtime.repository.get_me(principal.token, principal.user_id)


@router.get("/account/setup", response_model=AccountSetupOut)
def get_account_setup(principal: PrincipalDep, runtime: RuntimeDep) -> AccountSetupOut:
    """What this account still has to do after sign-up: none, needed or done.

    The database decides, from the caller's own token.
    """
    return runtime.repository.get_account_setup(principal.token)


@router.post("/account/setup", response_model=AccountSetupResultOut)
def complete_account_setup(
    body: AccountSetupIn, principal: PrincipalDep, runtime: RuntimeDep
) -> AccountSetupResultOut:
    """The first-login setup: the account's one business (name from sign-up), caller as Owner.

    Idempotent: a repeat, a double click or a second tab returns the same business. The API
    sets nothing; the database checks everything.
    """
    if body.accepted_terms_version is not None or body.accepted_privacy_version is not None:
        # job BI: the evidence is written first (idempotent), so a business is never made
        # for a version that is not current
        record_acceptance(
            runtime,
            principal.token,
            body.accepted_terms_version,
            body.accepted_privacy_version,
            "setup",
        )
    other = body.business_type == OTHER_ID
    if other != (body.business_label is not None):
        # "other" needs its words; any other type takes none
        raise ApiError(
            422,
            "validation_error",
            "The request was not valid.",
            extra={"fields": ["business_label"]},
        )
    result = runtime.repository.complete_setup(
        principal.token, internal_code(body.business_type), body.language
    )
    if other and runtime.workspace is not None:
        words = {"type": OTHER_ID, "type_label": body.business_label}
        runtime.workspace.save_business(principal.token, result.tenant_id, words)
    return result


def _checked_pack(runtime: Any, pack: str | None) -> str | None:
    if pack is None:
        return None
    code = internal_code(pack)
    listed = runtime.pack_registry.selectable().packs if runtime.pack_registry is not None else []
    if code not in {p.pack_id for p in listed}:
        raise ApiError(
            422, "validation_error", "The request was not valid.", extra={"fields": ["pack"]}
        )
    if runtime.packs is None:
        raise ApiError(503, "packs_unavailable", "Business types are not available on this system.")
    return code


@router.post("/tenants", response_model=TenantDetailOut)
def create_tenant(
    body: CreateTenantIn, principal: PrincipalDep, runtime: RuntimeDep
) -> TenantDetailOut:
    """Create a tenant and become its Owner. Idempotent: the Owner retrying the same slug gets the
    same tenant back (HTTP 200), with no duplicate tenant, membership or audit event."""
    code = _checked_pack(runtime, body.pack)   # checked BEFORE anything is made
    tenant = runtime.repository.create_tenant(principal.token, body.name, body.slug)
    if code is not None and runtime.packs is not None:   # the creator is the Owner now
        runtime.packs.workspace_pack_set(principal.token, tenant.id, code)
    return TenantDetailOut(id=tenant.id, name=tenant.name, slug=tenant.slug, role=Role.OWNER)


@router.get("/tenants/{tenant_id}", response_model=TenantWithPlanOut)
def get_tenant(ctx: AnyMember, runtime: RuntimeDep) -> TenantWithPlanOut:
    # fast-reads (30 Dec 2026): the plan and the assistant's name do not depend on each other:
    # side by side; a failure fails the answer exactly as before (the plan's first)
    plan_o, name_o = side_reads.together(
        lambda: runtime.repository.get_plan(ctx.principal.token, ctx.tenant.id),
        lambda: runtime.repository.get_assistant_name(ctx.principal.token, ctx.tenant.id),
    )
    plan = plan_o.value()
    assistant_name = name_o.value()
    return TenantWithPlanOut(
        assistant_name=assistant_name,
        id=ctx.tenant.id,
        name=ctx.tenant.name,
        slug=ctx.tenant.slug,
        role=ctx.role,
        plan=plan.plan,
        workspace_limit=plan.workspace_limit,
        trial_started_at=plan.trial_started_at,
    )


@router.get("/tenants/{tenant_id}/members", response_model=MemberListOut)
def list_members(ctx: AnyMember, runtime: RuntimeDep) -> MemberListOut:
    return runtime.repository.list_members(ctx.principal.token, ctx.tenant.id)


@router.get("/tenants/{tenant_id}/audit-events", response_model=AuditEventListOut)
def list_audit_events(
    ctx: OwnerOrAdmin,
    runtime: RuntimeDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before_id: Annotated[int | None, Query(ge=1)] = None,
) -> AuditEventListOut:
    return runtime.repository.list_audit_events(
        ctx.principal.token, ctx.tenant.id, limit=limit, before_id=before_id
    )
