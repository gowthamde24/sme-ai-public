"""Two read routes under /v1/tenants/{tenant_id} (docs/contracts/insights.md):

  GET /performance?days=7|30|90&include_test=false     Owner, Admin, Sales   qualified rate, never reached, callbacks, speed to first call, attempts to reach, the funnel, by day, by hour (busiest hours)
  GET /billing/usage-by-employee?days=7|30|90           Owner, Admin         spend, calls, averages and share per AI employee, searches, the runway, the Billing overview totals

Each is ONE database function that answers only what the caller's role may read; a number with nothing under it is null, never 0 and never made up. Money is paise with a `_text` beside it.
NOTE: no `from __future__ import annotations` (FastAPI attaches the models at registration)."""

# ruff: noqa: E501

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError
from app.hardening import side_reads
from app.pricing.inr import inr
from app.rpc_base import RpcClient
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["insights"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Reader = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]


def _days(days: int) -> int:
    if days not in (7, 30, 90):   # the one validation shape: the field is named, the value never echoed
        raise ApiError(422, "validation_error", "Choose 7, 30 or 90 days.", extra={"fields": ["days"]})
    return days


class PostgrestInsights:
    def __init__(self, rest_url: str, anon_key: str) -> None:
        self._rpc = RpcClient(rest_url, anon_key, timeout=10.0)

    def performance(self, token: str, tenant_id: Any, days: int, include_test: bool) -> dict[str, Any]:
        return self._rpc.object(token, "performance_summary", {"p_tenant_id": str(tenant_id), "p_days": days, "p_include_test": include_test})

    def usage_by_employee(self, token: str, tenant_id: Any, days: int) -> dict[str, Any]:
        return self._rpc.object(token, "billing_usage_by_employee", {"p_tenant_id": str(tenant_id), "p_days": days})


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QualificationCountsOut(_Out):
    qualified: int
    rejected: int
    unclear: int


class CallTotalsOut(_Out):
    total: int
    answered: int
    qualified: int   # answered, and: the job's rule said qualified when the call has a stored result, else the category is interested, visit_booked or order_likely
    callbacks: int   # answered, and the person asked for a call back later
    answer_rate: float | None   # outgoing calls that were answered / outgoing calls; null with no outgoing calls
    qualified_rate: float | None   # qualified / answered; null with no answered calls
    qualification: QualificationCountsOut | None = None   # answered calls by the job's rule (docs/contracts/qualification.md); null until an answered call has a result


class FunnelOut(_Out):
    received: int   # leads that arrived in the period
    dialed: int   # ... of those, with at least one outgoing call
    answered: int
    qualified: int
    visit_booked: int


class DayOut(_Out):
    day: str   # a date in India time
    calls: int
    answered: int
    qualified: int


class HourOut(_Out):
    hour: int   # 0 to 23, India time
    calls: int   # calls that rang or were answered in that hour of the day, over the whole period
    answered: int


class PerformanceOut(_Out):
    days: int
    include_test: bool
    attempt_limit: int   # "never reached" = this many outgoing attempts and no answered call
    calls: CallTotalsOut
    never_reached: int
    speed_to_first_call_median_s: int | None   # median seconds from a lead arriving to our first outgoing call; null when no lead was dialed
    avg_attempts_to_reach: float | None   # outgoing attempts up to and including the first answered one, averaged; null when no lead was reached
    funnel: FunnelOut
    by_day: list[DayOut]
    by_hour: list[HourOut] = Field(default_factory=list)   # busiest hours (9 Dec): 24 rows, hour 0 to 23 India time, zeros included; empty only while the database predates the field


class EmployeeUsageOut(_Out):
    employee_id: str
    name: str
    role: str
    is_default: bool
    status: str
    spent_paise: int
    spent_text: str
    calls: int
    minutes: float
    avg_paise_per_call: int | None
    avg_per_call_text: str | None
    avg_call_seconds: int | None
    share: float | None   # of everything spent in the period; null when nothing was spent


class SearchUsageOut(_Out):
    spent_paise: int
    spent_text: str
    searches: int
    share: float | None


class RentUsageOut(_Out):
    """Audit 22 Dec (item 10): the money in the period that is neither a call nor a search (the phone number's rent and first month, an extra line's month, a rare adjustment), so the rows add up to the total."""

    label: str   # "Phone number and other charges"
    spent_paise: int
    spent_text: str
    share: float | None


class TopUpOut(_Out):
    at: datetime
    amount_paise: int
    amount_text: str


class UsageByEmployeeOut(_Out):
    days: int
    total_spent_paise: int
    total_spent_text: str
    employees: list[EmployeeUsageOut]
    searches: SearchUsageOut
    balance_paise: int
    balance_text: str
    # audit 22 Dec (item 11): the pace is calls and searches only (the last 7 days / 7); the monthly rent is NOT daily spending. Null when no call or search cost anything in 7 days
    daily_spend_paise: int | None
    runway_days: int | None   # balance / daily spend, rounded down; null with no daily spend
    runway_text: str | None   # "about 12 days"
    spent_24h_paise: int
    spent_24h_text: str
    calls_30d: int
    calls_from: Literal["charges", "calls"] = "charges"   # 23 Dec 2026: where calls and minutes come from. charges = charged calls only; calls = a billing-exempt workspace, its real calls (no test call; migration 998798). An older database says nothing: charges
    last_top_up: TopUpOut | None
    rent: RentUsageOut | None = None   # audit 22 Dec (item 10): the "Phone number and other charges" row (everything that is neither a call nor a search: the usage answer has no finer kind); null when the period has none


def _repo(runtime: Runtime) -> Any:
    repo = getattr(runtime, "insights", None)
    if repo is None:
        raise ApiError(503, "insights_unavailable", "This is not available right now.")
    return repo


@router.get("/performance", response_model=PerformanceOut)
def performance(ctx: Reader, runtime: RuntimeDep, days: Annotated[int, Query()] = 30, include_test: bool = False) -> PerformanceOut:
    return PerformanceOut.model_validate(_repo(runtime).performance(ctx.principal.token, ctx.tenant.id, _days(days), include_test))


@router.get("/billing/usage-by-employee", response_model=UsageByEmployeeOut)
def usage_by_employee(ctx: OwnerAdmin, runtime: RuntimeDep, days: Annotated[int, Query()] = 30) -> UsageByEmployeeOut:
    # fast-reads (30 Dec 2026): the asked days and the 7 days for the pace are read side by side (both were read one after another); the asked days decide first, as before
    asked = _days(days)
    d_o, week_o = side_reads.together(
        lambda: _repo(runtime).usage_by_employee(ctx.principal.token, ctx.tenant.id, asked),
        lambda: None if asked == PACE_DAYS else _repo(runtime).usage_by_employee(ctx.principal.token, ctx.tenant.id, PACE_DAYS),
    )
    d = d_o.value()
    employees = [
        {**e, "spent_text": inr(int(e["spent_paise"])), "avg_per_call_text": inr(int(e["avg_paise_per_call"])) if e.get("avg_paise_per_call") is not None else None}
        for e in d.get("employees") or []
    ]
    s = d.get("searches") or {"spent_paise": 0, "searches": 0, "share": None}
    top = d.get("last_top_up")
    week = d if int(d["days"]) == PACE_DAYS else (week_o.value() if asked != PACE_DAYS else _repo(runtime).usage_by_employee(ctx.principal.token, ctx.tenant.id, PACE_DAYS))
    daily, runway = pace(week, int(d["balance_paise"]))
    return UsageByEmployeeOut.model_validate({
        "days": d["days"], "total_spent_paise": d["total_spent_paise"], "total_spent_text": inr(int(d["total_spent_paise"])), "employees": employees,
        "searches": {**s, "spent_text": inr(int(s["spent_paise"]))}, "balance_paise": d["balance_paise"], "balance_text": inr(int(d["balance_paise"])),
        "daily_spend_paise": daily, "runway_days": runway, "runway_text": None if runway is None else ("about 1 day" if runway == 1 else f"about {runway} days"),
        "spent_24h_paise": d["spent_24h_paise"], "spent_24h_text": inr(int(d["spent_24h_paise"])), "calls_30d": d["calls_30d"], "calls_from": "calls" if d.get("calls_from") == "calls" else "charges",
        "last_top_up": None if not top else {**top, "amount_text": inr(int(top["amount_paise"]))},
        "rent": rent_row(d),
    })


PACE_DAYS = 7
RENT_LABEL = "Phone number and other charges"   # honest: the row is the total minus calls and searches (rent, first month, extra lines, adjustments), the answer has no kind to keep rent alone


def _calls_and_searches(d: dict[str, Any]) -> int:
    return sum(int(e.get("spent_paise") or 0) for e in d.get("employees") or []) + int((d.get("searches") or {}).get("spent_paise") or 0)


def rent_row(d: dict[str, Any]) -> dict[str, Any] | None:
    """The period's money that is not a call or a search (the database's total minus the employees' calls and the searches): mostly the number's rent. Null when there is none. Read only, from the same answer."""
    total = int(d.get("total_spent_paise") or 0)
    rest = total - _calls_and_searches(d)
    if rest <= 0:
        return None
    return {"label": RENT_LABEL, "spent_paise": rest, "spent_text": inr(rest), "share": round(rest / total, 4) if total > 0 else None}


def pace(week: dict[str, Any], balance_paise: int) -> tuple[int | None, int | None]:
    """(daily spend, days left) from the last 7 days' calls and searches only: the monthly rent is not counted as daily spending (audit 22 Dec, item 11). (None, None) when they cost nothing."""
    spent = _calls_and_searches(week)
    if spent <= 0:
        return None, None
    daily = max(1, round(spent / PACE_DAYS))
    return daily, max(0, balance_paise) * PACE_DAYS // spent


__all__ = ["router"]
