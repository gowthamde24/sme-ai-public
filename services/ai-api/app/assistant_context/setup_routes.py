"""The guided first setup, "talk once, confirm", under /v1/tenants/{tenant_id}/ai-assistant/setup (app/assistant_context/setup.py).

  POST /ai-assistant/setup/draft    Owner, Admin. {kind: text|file, text?, filename?, content_base64?, language} -> {draft_id, answers: [{field, value, words}], missing}. One model call; NOTHING is saved.
  POST /ai-assistant/setup/confirm  {draft_id, field, value} -> {field, saved: true, where}. ONE field through its own save path and that path's role rule: name, town, address_line (the business profile: Owner);
                                    hours (the visit settings: Owner, Admin); items, prices, price_ranges (a sell list: Owner, Admin, second factor; only the Owner sets an amount); never_promise, call_back_person
                                    (talk training: Owner). The route itself admits Owner and Admin; a Sales member or a Viewer gets 403 before anything is read.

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
