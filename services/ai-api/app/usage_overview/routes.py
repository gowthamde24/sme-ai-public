"""GET /v1/tenants/{tenant_id}/usage/overview?days=7|30|90 (Owner, Admin): what the workspace has used, in one answer for a Usage page (docs/contracts/usage-overview.md).

Off unless USAGE_OVERVIEW=on (the route answers 404). Read only. Each part comes from a number that already exists and is independent: a part that cannot answer is None with a reason word, never a made-up 0, and the rest still comes back.
NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from app import spend_limits
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.tenancy.models import Role
from app.today import service as today_service
from app.usage_overview import shape

logger = logging.getLogger("app.usage_overview")
router = APIRouter(prefix="/v1/tenants/{tenant_id}/usage", tags=["usage"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
DAYS = (7, 30, 90)


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AiPart(_Out):
    today_percent: int | None
    month_percent: int | None
    spent_today_rupees: float | None
    state: str | None
    reason: str | None


class TalkingPart(_Out):
    today_minutes: float | None
    day_limit_minutes: float | None
    month_minutes: float | None
    live_month_minutes: float | None
    voice_notes_today_minutes: float | None
    voice_notes_month_minutes: float | None
    reason: str | None


class CallsPart(_Out):
    last_30_days_minutes: float | None
    reason: str | None


class TeamItem(_Out):
    name: str
    role: str | None
    calls: int | None
    minutes: float | None
    spent_rupees: float | None


class TeamPart(_Out):
    days: int
    items: list[TeamItem] | None
    reason: str | None


class UsageOverviewOut(_Out):
    ai: AiPart
    talking: TalkingPart
    calls: CallsPart
    team: TeamPart


def _safe(name: str, fn: Any, *args: Any) -> Any:
    """One source down must not close the page: None, and a log line with the class only."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001
        logger.warning("usage overview: %s unavailable (%s)", name, exc.__class__.__name__)
        return None


def _ledger(runtime: Runtime, ctx: TenantContext) -> tuple[int | None, int | None]:
    """(seconds used today, the day's limit) of the shared talking-time ledger, read from the database."""
    bv = runtime.browser_voice
    if bv is None or bv.ledger._store is None:
        return None, None
    spend_limits.apply_talk_day(runtime, ctx)
    bv.ledger.sync(ctx.tenant.id, ctx.principal.token)
    limit = bv.ledger.day_limit(ctx.tenant.id)
    return max(0, limit - int(bv.ledger.seconds_left(ctx.tenant.id))), limit


def _ledger_month(runtime: Runtime, ctx: TenantContext) -> int | None:
    """Seconds of the month so far (migration 20261231997000). A database without that function answers an error: the caller says 'not tracked'."""
    bv = runtime.browser_voice
    if bv is None or bv.ledger._store is None:
        return None
    read = getattr(bv.ledger._store, "month", None)   # not part of the store protocol: a store without it has no month
    if read is None:
        return None
    answer = read(ctx.principal.token, ctx.tenant.id)
    seconds = answer.get("seconds") if isinstance(answer, dict) else None
    return seconds if isinstance(seconds, int) and not isinstance(seconds, bool) else None


def _ai_percent(repo: Any, token: str, tenant: Any) -> dict[str, Any]:
    return today_service.shape_ai_usage_percent(repo.ai_usage_percent(token, tenant)).model_dump()


def _ai_today(repo: Any, token: str, tenant: Any) -> dict[str, Any]:
    return today_service.shape_ai_usage(repo.ai_usage(token, tenant)).model_dump()


@router.get("/overview", response_model=UsageOverviewOut)
def usage_overview(ctx: Manager, runtime: RuntimeDep, days: Annotated[int, Query()] = 30) -> dict[str, Any]:
    if not runtime.usage_overview:
        raise not_found()
    if days not in DAYS:
        raise ApiError(422, "invalid_days", "Choose 7, 30 or 90 days.", extra={"fields": ["days"]})
    token, tenant = ctx.principal.token, ctx.tenant.id
    today_repo, insights, notes_repo = runtime.today, getattr(runtime, "insights", None), runtime.voice_notes
    percent = _safe("ai", _ai_percent, today_repo, token, tenant) if today_repo is not None else None
    spent = _safe("ai_today", _ai_today, today_repo, token, tenant) if today_repo is not None else None
    used, limit = _safe("ledger", _ledger, runtime, ctx) or (None, None)
    month = _safe("ledger_month", _ledger_month, runtime, ctx)
    notes = _safe("voice_notes", notes_repo.usage, token, tenant) if notes_repo is not None else None
    thirty = _safe("calls", insights.usage_by_employee, token, tenant, 30) if insights is not None else None
    team = thirty if days == 30 else (_safe("team", insights.usage_by_employee, token, tenant, days) if insights is not None else None)
    return {
        "ai": shape.ai_section(_plain(percent), _plain(spent)), "talking": shape.talking_section(used, limit, _plain(notes), month),
        "calls": shape.calls_section(_plain(thirty)), "team": shape.team_section(_plain(team), days),
    }


def _plain(value: Any) -> dict[str, Any] | None:
    """The repositories answer a dict (the shaping of the other routes is not needed: only the raw numbers are read)."""
    return value if isinstance(value, dict) else None
