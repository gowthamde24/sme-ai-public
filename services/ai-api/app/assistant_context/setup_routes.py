"""The guided first setup, "talk once, confirm", under /v1/tenants/{tenant_id}/ai-assistant/setup (app/assistant_context/setup.py).

  POST /ai-assistant/setup/draft    Owner, Admin. {kind: text|file, text?, filename?, content_base64?, language} -> {draft_id, answers: [{field, value, words}], missing, owner_only,
                                    items_cut?, items_total?}. One model call; NOTHING is saved. owner_only (always): the fields the caller's role cannot save at /confirm ([] for the Owner; for an Admin
                                    name, town, address_line, price_ranges, prices, never_promise, call_back_person, in FIELDS order: setup.CONFIRM_ROLES, the rule /confirm itself uses). items_cut and items_total only when more
                                    than 50 items were named: items_total is how many (a lower bound when the model stopped at its own cap of 60).
                                    A "change" for the billing gate, not a "spend": a shop still waiting for WhatsApp may set up; a read-only workspace may not. Its cost: the model's daily cost cap, and
                                    at most 10 drafts an hour and 30 a day per workspace (429 rate_limited with Retry-After).
  POST /ai-assistant/setup/confirm  {draft_id, field, value} -> {field, saved: true, where}. ONE field through its own save path and that path's role rule: name, town, address_line (the business profile: Owner);
                                    hours (the visit settings: Owner, Admin); items, prices, price_ranges (a sell list: Owner, Admin, second factor; only the Owner sets an amount); never_promise, call_back_person
                                    (talk training: Owner). Never rate limited (the review page confirms up to nine fields in a row). The route itself admits Owner and Admin; a Sales member or a Viewer gets 403 before anything is read.

NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.assistant_context import setup
from app.assistant_context.setup import SetupConfirmIn, SetupConfirmOut, SetupDraftIn, SetupDraftOut
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/ai-assistant/setup", tags=["ai-assistant"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]


@router.post("/draft", response_model=SetupDraftOut)
def setup_draft(body: SetupDraftIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> SetupDraftOut:
    return setup.draft(runtime, ctx, body)


@router.post("/confirm", response_model=SetupConfirmOut)
def setup_confirm(body: SetupConfirmIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> SetupConfirmOut:
    return setup.confirm(runtime, ctx, body)
