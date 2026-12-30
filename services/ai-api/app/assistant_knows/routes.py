# ruff: noqa: E501
"""GET /v1/tenants/{tenant_id}/ai-assistant/knows: "What your assistant knows / what is missing" for the guided setup. Owner or Admin only (the route AND the database).
The answer always says setup_draft: true (this API has POST /ai-assistant/setup/draft, for the same roles).

Three reads, each with the caller's OWN token: the call's fact pack (public.phone_fact_pack: required; a refused or failed read is an answer with available=false, never a 500; a rejected sign-in stays a 401), the business
profile (workspace_business_get) and Talk training (talk_training_get). A profile or training read that fails only makes its own items known=false.

NOTE: no `from __future__ import annotations` here (the dependencies are read from the signature at registration time)."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.assistant_knows.models import KnowsOut
from app.assistant_knows.service import derive, not_available
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.hardening import side_reads
from app.tenancy.models import Role
from app.tenancy.repository import Forbidden, RepositoryError, TokenRejected

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/tenants/{tenant_id}/ai-assistant", tags=["ai-assistant"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]


def _profile(runtime: Runtime, ctx: TenantContext) -> dict[str, Any] | None:
    repo = getattr(runtime, "workspace", None)
    if repo is None:
        return None
    try:
        row = repo.business(ctx.principal.token, ctx.tenant.id)
    except Exception as exc:   # noqa: BLE001 - optional source: its items are known=false
        logger.info("assistant knows: profile not read (%s)", exc.__class__.__name__)
        return None
    return row if isinstance(row, dict) else None


def _training(runtime: Runtime, ctx: TenantContext) -> tuple[dict[str, Any] | None, bool]:
    repo = getattr(runtime, "talk_training", None)
    if repo is None:
        return None, False
    try:
        row = repo.get(ctx.principal.token, ctx.tenant.id)
    except Exception as exc:   # noqa: BLE001 - optional source: its items are known=false
        logger.info("assistant knows: training not read (%s)", exc.__class__.__name__)
        return None, False
    return (row if isinstance(row, dict) else None), True


@router.get("/knows", response_model=KnowsOut)
def knows(ctx: OwnerAdmin, runtime: RuntimeDep) -> KnowsOut:
    repo = runtime.assistant_knows
    if repo is None:
        return not_available("unavailable")
    # fast-reads (30 Dec 2026): the four reads do not depend on each other: side by side. The fact pack decides first, with the same branches as before; the other three turn their own failure
    # into "not known", so when the fact pack refuses they were read for nothing, never shown.
    fact_o, training_o, profile_o, pack_o = side_reads.together(
        lambda: repo.fact_pack(ctx.principal.token, ctx.tenant.id),
        lambda: _training(runtime, ctx),
        lambda: _profile(runtime, ctx),
        lambda: _pack_id(runtime, ctx),
        stop_if_first_fails=True,   # a refused fact pack answers at once; the other three would only be thrown away
    )
    try:
        raw = fact_o.value()
    except TokenRejected:
        raise
    except Forbidden:
        return not_available("refused")
    except RepositoryError as exc:
        logger.info("assistant knows: fact pack not read (%s)", exc.__class__.__name__)
        return not_available("unavailable")
    training, training_ok = training_o.value()
    return derive(raw, profile_o.value(), training, training_ok=training_ok, pack_id=pack_o.value())


def _pack_id(runtime: Runtime, ctx: OwnerAdmin) -> str | None:
    """The workspace's business type, for the default of who calls back (as talk_training/routes.py reads it); None = the owner."""
    try:
        packs = getattr(runtime, "packs", None)
        if packs is not None:
            return str(packs.workspace_pack(ctx.principal.token, ctx.tenant.id).get("pack_id") or "") or None
    except Exception as exc:  # noqa: BLE001 - only the class is logged; the default is the owner
        logger.info("assistant knows: pack not read (%s)", exc.__class__.__name__)
    return None
