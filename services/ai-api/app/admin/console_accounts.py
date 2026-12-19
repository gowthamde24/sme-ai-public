# ruff: noqa: E501
"""Staff console P1, PR-8 "Account requests" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md): four buttons, each on the shop owner's own request, each seen by the shop. Behind ADMIN_ACTIONS
(an off switch answers 404), like every console button in app/admin/plus.py; a module of its own so the P1 pull requests do not collide.
  POST /v1/admin/businesses/{t}/plan/cancel                  owner or finance, CANCEL, fresh code: the database cancels at period end, then THE SAME provider call as the shop's own cancel
                                                             (PricingService.tell_provider_cancel: cancel_subscription(at_period_end=True)). Nothing is refunded.
  POST /v1/admin/businesses/{t}/deletion/{request_id}/cancel owner, the business's exact name (a person's account request: CANCEL-DELETION), fresh code
  POST /v1/admin/businesses/{t}/people/{user_id}/remove      owner, the member's masked e-mail, fresh code; never an owner, never a staff login
  POST /v1/admin/businesses/{t}/owner                        owner, the business's exact name AND the word OWNER, fresh code, a reason of 20 characters or more naming the verification
The DATABASE proves everything (supabase/migrations/20261231998470_console_account_requests.sql); this file only shapes requests and answers.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path
from pydantic import Field

from app.admin.plus import (
    ActionIn,
    AdminPlusRepository,
    AdminPlusService,
    ReasonCode,
    RuntimeDep,
    Tenant,
    _actions,
    _guard,
    _In,
    _reason,
)
from app.auth.deps import PrincipalDep
from app.billing.errors import NotSupportedError
from app.errors import ApiError
from app.pricing.service import PricingService

router = APIRouter(prefix="/v1/admin", tags=["admin-console-accounts"])


class PlanCancelIn(ActionIn):
    """Cancel the plan at the end of the paid period on the owner's request. confirm = CANCEL."""


class DeletionCancelIn(ActionIn):
    """Cancel a scheduled deletion on the owner's written request. confirm = the business's exact name (workspace), or CANCEL-DELETION (a member's own account request)."""


class MemberRemoveIn(ActionIn):
    """Remove a member on the owner's request. confirm = the member's masked e-mail as the screen shows it (x***@domain)."""


class OwnerChangeIn(_In):
    """Change the owner after a verified ownership dispute. The new owner must already be a member; the old owner becomes an admin, or is removed with `remove_old`."""
    new_owner: uuid.UUID
    old_owner: uuid.UUID
    remove_old: bool = False
    reason_code: ReasonCode
    reason_text: str = Field(min_length=20, max_length=300)   # names the verification (a ticket id)
    confirm_name: str = Field(min_length=1, max_length=200)
    confirm_word: str = Field(min_length=1, max_length=20)


def _db(service: AdminPlusService) -> AdminPlusRepository:
    return service._repo   # the console's own repository: the caller's token, the database decides


def _pricing(runtime: Any) -> PricingService:
    """The provider objects of the shop's own cancel. Without them the provider could not be told: refused before anything changes."""
    pricing = getattr(runtime, "pricing", None)
    if pricing is None:
        raise ApiError(503, "billing_unavailable", "The payment page is not available. Try again in a minute.")
    return pricing  # type: ignore[no-any-return]


@router.post("/businesses/{tenant_id}/plan/cancel")
def plan_cancel(tenant_id: Tenant, body: PlanCancelIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Cancel the business's plan at the end of the paid period on the owner's request (owner or finance; CANCEL; fresh code). The provider is told exactly as by the shop's own cancel; nothing is
    refunded; the data stays. The provider reference is never in the answer."""
    service = _actions(runtime)
    pricing = _pricing(runtime)
    got = _guard(lambda: _db(service).call(principal.token, "admin_plan_cancel", {"p_tenant_id": str(tenant_id), **_reason(body), "p_confirm": body.confirm}))
    try:
        pricing.tell_provider_cancel(got)
    except NotSupportedError:   # as the shop's own route answers it
        raise ApiError(503, "billing_unavailable", "The payment page is not available. Try again in a minute.") from None
    return got


@router.post("/businesses/{tenant_id}/deletion/{request_id}/cancel")
def deletion_cancel(tenant_id: Tenant, request_id: Annotated[uuid.UUID, Path()], body: DeletionCancelIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Cancel a scheduled deletion of this workspace, or of one of its members' accounts, on the owner's written request (owner; the exact name or CANCEL-DELETION; fresh code)."""
    service = _actions(runtime)
    return {"deletion": _guard(lambda: _db(service).call(principal.token, "admin_deletion_cancel", {"p_tenant_id": str(tenant_id), "p_request_id": str(request_id), **_reason(body), "p_confirm": body.confirm}))}


@router.post("/businesses/{tenant_id}/people/{user_id}/remove")
def member_remove(tenant_id: Tenant, user_id: Annotated[uuid.UUID, Path()], body: MemberRemoveIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Remove a member on the owner's request, with the shop's own side effects (leads unassigned, running work cancelled, invitations revoked). Owner; the masked e-mail; fresh code. Never an owner,
    never a staff login. Answers counts only."""
    service = _actions(runtime)
    return _guard(lambda: _db(service).call(principal.token, "admin_member_remove", {"p_tenant_id": str(tenant_id), "p_user_id": str(user_id), **_reason(body), "p_confirm": body.confirm}))


@router.post("/businesses/{tenant_id}/owner")
def owner_change(tenant_id: Tenant, body: OwnerChangeIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Change the owner after a verified ownership dispute (owner; the exact name AND OWNER; fresh code). The new owner is promoted first, then the old one demoted (or removed), so the business
    always keeps an owner."""
    service = _actions(runtime)
    return _guard(lambda: _db(service).call(principal.token, "admin_owner_change", {
        "p_tenant_id": str(tenant_id), "p_new_owner": str(body.new_owner), "p_old_owner": str(body.old_owner), "p_remove_old": body.remove_old, **_reason(body),
        "p_confirm_name": body.confirm_name, "p_confirm_word": body.confirm_word}))
