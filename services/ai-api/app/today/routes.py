"""Today, AI usage and the helpers' status under /v1/tenants/{tenant_id}/... (job AD / D3).

Reads only. Authorization, in order: a valid JWT (401); membership of the tenant in the PATH
(404 for unknown and foreign alike); for AI usage a role of Owner or Admin (403); then the
database reads under the caller's own row-level security. The API decides and writes nothing.

NOTE: no `from __future__ import annotations` here, for the same reason as
app/orders/routes.py (models are attached to the endpoint signatures at registration time).
"""

import logging
import threading
import time
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.auth.deps import (
    AnyMember,
    OwnerOrAdmin,
    Runtime,
    TenantContext,
    get_runtime,
    require_tenant_role,
)
from app.errors import ApiError
from app.hardening import admission, side_reads
from app.tenancy.models import Role
from app.today import morning, service
from app.today.models import (
    AgentStatusOut,
    AgentSwitchIn,
    AgentSwitchOut,
    AiUsageOut,
    AiUsagePercentOut,
    AiUsageWeekOut,
    BriefingOut,
    NavCountsOut,
    NeedsYouItem,
    SentOnRequestLine,
    TodayOut,
)

logger = logging.getLogger("app.today.routes")
router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["today"])

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _repo(runtime: Runtime) -> Any:
    if runtime.today is None:
        raise ApiError(503, "today_unavailable", "This is not available right now.")
    return runtime.today


_CALL_BACK_ROLES = (Role.OWNER, Role.ADMIN, Role.SALES)


def _phone_call_ids(rows: Any, kinds: tuple[str, ...] | None = None) -> list[uuid.UUID]:
    """The call ids of the raw waiting rows about a phone call (of these kinds), in their order. Asked BEFORE the rows are shaped, so the reads can start beside the name look-up; the answers are
    applied to the shaped items only, so a row the shaping leaves out only adds an id that is never used."""
    out: list[uuid.UUID] = []
    for row in rows if isinstance(rows, list) else []:
        target = row.get("target") if isinstance(row, dict) else None
        if isinstance(target, dict) and target.get("type") == "phone_call" and (kinds is None or row.get("kind") in kinds):
            try:
                out.append(uuid.UUID(str(target.get("id"))))
            except ValueError:
                continue
    return out


def _apply_numbers(runtime: Runtime, ctx: TenantContext, out: TodayOut, numbers: dict[uuid.UUID, Any] | None) -> None:
    """The numbers kept for the calls somebody must return (migration 20261231995200): Owner, Admin, Sales only; no number is no change to the screen."""
    if runtime.calls is None or ctx.role not in _CALL_BACK_ROLES or numbers is None:
        return
    for item in out.needs_you:
        if item.kind in service.CALL_BACK_KINDS and item.target.type == "phone_call":
            item.call_back = numbers.get(item.target.id)


def _apply_test_calls(needs: list[NeedsYouItem], tests: set[uuid.UUID] | None) -> None:
    """Audit 22 Dec (item 25): a to-do made from a test call stays listed, marked `from_test_call`."""
    if tests is None:
        return
    for item in needs:
        if item.target.type == "phone_call":
            item.from_test_call = item.target.id in tests


def _attach_test_calls(runtime: Runtime, ctx: TenantContext, needs: list[NeedsYouItem]) -> None:
    service.mark_test_calls(runtime.calls, ctx.principal.token, ctx.tenant.id, needs)


def _sent_on_request_count(runtime: Runtime, ctx: TenantContext) -> int | None:
    """"3 sent on request today": only for Owner, Admin and Sales, only while SEND_ON_REQUEST is on. A failing read is None: Today stays as it was."""
    repo = getattr(runtime, "send_on_request", None)
    if repo is None or ctx.role not in _CALL_BACK_ROLES:
        return None
    try:
        return int(repo.today_count(ctx.principal.token, ctx.tenant.id))
    except Exception:  # noqa: BLE001 - Today never fails because of a count
        return None


@router.get("/today", response_model=TodayOut)
def get_today(ctx: AnyMember, runtime: RuntimeDep) -> TodayOut:
    """What waits for the caller, money held on closed orders, open orders, the last five steps.

    Shaped by the caller's role (the database decides what each role may read). fast-reads (30 Dec 2026): the reads that do not depend on each other run side by side
    (app/hardening/side_reads.py); the answer is the same as when they ran one after another.
    """
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    repo = _repo(runtime)
    summary, sent = side_reads.together(lambda: repo.today_summary(token, tenant_id), lambda: _sent_on_request_count(runtime, ctx))
    raw = summary.value()
    rows = raw.get("needs_you") if isinstance(raw, dict) else None
    calls = runtime.calls
    every_call = _phone_call_ids(rows)
    call_backs = _phone_call_ids(rows, service.CALL_BACK_KINDS)
    named, numbers, tests = side_reads.together(
        lambda: service.name_people(runtime, token, tenant_id, rows) if isinstance(raw, dict) else None,
        lambda: (calls.call_back_numbers(token, tenant_id, call_backs) if call_backs else None) if calls is not None and ctx.role in _CALL_BACK_ROLES else None,
        lambda: (calls.test_call_ids(token, tenant_id, every_call) if every_call else None) if calls is not None else None,
    )
    named.value()
    out = service.shape_today(raw)
    _apply_numbers(runtime, ctx, out, numbers.value())
    _apply_test_calls(out.needs_you, tests.value())
    n = sent.value()
    if n is not None and n > 0:
        out.sent_on_request = SentOnRequestLine(count=n, sentence=f"{n} sent on request today")
    return out


@router.get("/today/morning", response_model=morning.MorningOut)
def get_today_morning(ctx: AnyMember, runtime: RuntimeDep) -> morning.MorningOut:
    """The owner's morning page in one read (docs/contracts/today-morning.md): the day's numbers with yesterday's, what waits, what is coming up, each helper's line, the heads-up strip, the set-up steps.
    Any member; the timeline and the team lines are for Owner, Admin and Sales (empty for a Viewer). Reads only."""
    repo = _repo(runtime)
    # fast-reads (30 Dec 2026): the six reads do not depend on each other: side by side. The two that fail the page (the morning numbers, then Today) are looked at first and in the old order;
    # the others turn their own failure into None, as before. The test-call marks need Today's items, so they come after.
    raw_o, today_o, lanes_o, credits_o, hours_o, handover_o = side_reads.together(
        lambda: repo.morning(ctx.principal.token, ctx.tenant.id),
        lambda: repo.today_summary(ctx.principal.token, ctx.tenant.id),
        lambda: _team_lanes(runtime, ctx),
        lambda: _credits(runtime, ctx),
        lambda: _hours_step(runtime, ctx),
        lambda: _handover_step(runtime, ctx),
        stop_if_first_fails=True,   # a failing morning read fails the page at once; the others would only be thrown away
    )
    raw = raw_o.value()
    today = service.shape_today(today_o.value())
    _attach_test_calls(runtime, ctx, today.needs_you)
    lanes = lanes_o.value()
    extras: dict[str, bool | None] = {"opening_hours": hours_o.value(), "handover_rules": handover_o.value()}
    try:
        return morning.shape_morning(raw, today, lanes, ctx.tenant.name, credits_o.value(), extras)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ApiError(502, "bad_gateway", "Today answer could not be read.") from None


def _credits(runtime: Runtime, ctx: TenantContext) -> int | None:
    """The wallet's balance in whole credits (1 credit = Rs 1, the owner's decision of 9 Dec 2026): the wallet's paise divided by 100, rounded DOWN. Only for the people who see Billing (Owner, Admin) and never
    for a billing-exempt workspace (it is never asked to pay). None when billing v2 is off or a read fails: the page never fails for it.
    (30 Dec 2026: this was always None: it called .get() on the BalanceOut the pricing service returns, and the error was swallowed.)"""
    from app.pricing.routes import _exempt_known

    pricing = getattr(runtime, "pricing", None)
    if pricing is None or ctx.role not in (Role.OWNER, Role.ADMIN):
        return None
    try:
        if _exempt_known(runtime, ctx.principal.token, ctx.tenant.id) is not False:   # exempt, or not known: say nothing about money
            return None
        paise = pricing.balance(ctx.principal.token, ctx.tenant.id).balance_paise
        return max(0, int(paise) // 100) if isinstance(paise, int) and not isinstance(paise, bool) else None
    except Exception:  # noqa: BLE001 - a wallet read never fails the morning page
        return None


def _setup_extras(runtime: Runtime, ctx: TenantContext) -> dict[str, bool | None]:
    """Two set-up steps read from the settings that own them: the shop's opening hours were saved (not the defaults) and at least one hand-over person is set. A read that fails is None: the step is left out of the list, never guessed."""
    return {"opening_hours": _hours_step(runtime, ctx), "handover_rules": _handover_step(runtime, ctx)}


def _hours_step(runtime: Runtime, ctx: TenantContext) -> bool | None:
    visits = getattr(runtime, "visits", None)
    if visits is None:
        return None
    try:
        return not bool(visits.settings_get(ctx.principal.token, ctx.tenant.id).get("is_default"))
    except Exception as exc:  # noqa: BLE001 - a set-up step never fails the morning page
        logger.info("today morning: the hours step could not be read (%s)", exc.__class__.__name__)
        return None


def _handover_step(runtime: Runtime, ctx: TenantContext) -> bool | None:
    call_settings = getattr(runtime, "call_settings", None)
    if call_settings is None or ctx.role not in (Role.OWNER, Role.ADMIN):
        return None
    try:
        return bool(call_settings.get(ctx.principal.token, ctx.tenant.id).settings.handover)
    except Exception as exc:  # noqa: BLE001
        logger.info("today morning: the hand-over step could not be read (%s)", exc.__class__.__name__)
        return None


def _team_lanes(runtime: Runtime, ctx: TenantContext) -> list[dict[str, Any]] | None:
    """The helpers' lines from the AI team's day (the same cached read the AI team screen uses); a failing read leaves the page without the lines, never without the page."""
    if ctx.role not in (Role.OWNER, Role.ADMIN, Role.SALES) or getattr(runtime, "ai_team", None) is None:
        return None
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        from app.ai_team import routes as ai_team_routes
        from app.ai_team import service as ai_team_service

        on = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        return ai_team_service.day_out(ctx.tenant.id, ai_team_routes._raw_day(runtime, ctx, on))["lanes"]  # type: ignore[no-any-return]
    except Exception:  # noqa: BLE001 - the team's lines never fail the morning page
        return None


@router.get("/ai-usage/today", response_model=AiUsageOut)
def get_ai_usage_today(ctx: OwnerOrAdmin, runtime: RuntimeDep) -> AiUsageOut:
    """Today's (Asia/Kolkata day) AI spend against the daily cap, in paise. Owner, Admin."""
    return service.shape_ai_usage(_repo(runtime).ai_usage(ctx.principal.token, ctx.tenant.id))


@router.get("/ai-usage", response_model=AiUsagePercentOut)
def get_ai_usage(ctx: OwnerOrAdmin, runtime: RuntimeDep) -> AiUsagePercentOut:
    """How much of today's (India day) and this month's AI allowance is used, as percentages. Owner, Admin. No amounts."""
    return service.shape_ai_usage_percent(
        _repo(runtime).ai_usage_percent(ctx.principal.token, ctx.tenant.id)
    )


@router.get("/ai-usage/week", response_model=AiUsageWeekOut)
def get_ai_usage_week(ctx: OwnerOrAdmin, runtime: RuntimeDep) -> AiUsageWeekOut:
    """This week's (Monday to Sunday, India time) share of the AI allowance as a percentage, and when the week resets. Owner, Admin. No amounts, no counts."""
    return service.shape_ai_usage_week(
        _repo(runtime).ai_usage_week(ctx.principal.token, ctx.tenant.id)
    )


@router.get("/agents/status", response_model=list[AgentStatusOut])
def get_agents_status(ctx: AnyMember, runtime: RuntimeDep) -> list[AgentStatusOut]:
    """The seven helpers, always all seven in the same order, each with its latest real event."""
    return service.shape_agents(_repo(runtime).agents_status(ctx.principal.token, ctx.tenant.id))


# ---------------------------------------------------------------------------------------------------------------------------------- the sidebar's counts
NAV_TTL_S = 30.0
_NAV_MAX = 5000
_nav_cache: dict[tuple[uuid.UUID, str], tuple[float, dict[str, Any]]] = {}
_nav_lock = threading.Lock()


# the roles public.followup_due_candidates lets in (L0 of migration 20261028090000); anyone else gets null, never false
_FOLLOWUP_READERS = frozenset({Role.OWNER, Role.ADMIN, Role.SALES})


def _followups_on(runtime: Runtime, ctx: TenantContext) -> bool | None:
    """Is a follow-up policy in force for this workspace today? The due list's own read with its smallest page (one candidate, one lead examined): it answers policy_in_force first. None when the role may not
    call it, follow-ups are not configured, or the read fails: the counts never fail because of it."""
    if ctx.role not in _FOLLOWUP_READERS or runtime.followups is None:
        return None
    try:
        page = runtime.followups.due_candidates(ctx.principal.token, ctx.tenant.id, after=None, limit=1, scan_max=1)
        in_force = page.policy_in_force
    except Exception as exc:  # noqa: BLE001 - a badge hint, never a reason to fail the counts
        logger.info("nav counts: whether follow-ups are on could not be read (%s)", exc.__class__.__name__)
        return None
    return in_force if isinstance(in_force, bool) else None


def _rows_not_calls(runtime: Runtime, ctx: TenantContext, raw: dict[str, Any]) -> dict[str, Any]:
    """`needs_you` as the rows a person has to handle: the same customer asking again for the same visit is one. Two more reads, and only when two things or more wait; when they fail the number stays the database's and `visit_repeats` is null."""
    if "visit_repeats" in raw:
        # fast-reads (30 Dec 2026, migration 20261231998891): the database counts the repeats by the same rule and keeps needs_you GROSS (so an older API that subtracts by itself stays right);
        # this API takes them off. An older database leaves the key out and this falls back to the two reads.
        repeats, gross = raw.get("visit_repeats"), raw.get("needs_you")
        if isinstance(repeats, int) and not isinstance(repeats, bool) and isinstance(gross, int):
            return {**raw, "needs_you": max(0, gross - repeats)}
        return raw
    waiting = raw.get("needs_you")
    if not isinstance(waiting, int) or waiting < 2:
        return raw
    try:
        needs = service.shape_today(_repo(runtime).today_summary(ctx.principal.token, ctx.tenant.id)).needs_you
        again = service.visit_repeats(runtime, ctx.principal.token, ctx.tenant.id, needs)
    except Exception as exc:  # noqa: BLE001 - a badge never fails because of this
        logger.info("nav counts: the repeated visit requests could not be read (%s)", exc.__class__.__name__)
        return raw
    return {**raw, "needs_you": max(0, waiting - again), "visit_repeats": again}


@router.get("/nav-counts", response_model=NavCountsOut)
def get_nav_counts(ctx: AnyMember, runtime: RuntimeDep) -> dict[str, Any]:
    """The sidebar's counts in one cheap read (docs/contracts/nav-counts.md): each by the caller's role, null = not for you. Kept 30 s per person and workspace (new_leads is per person: what THEY
    have not opened), so a page that polls on focus costs at most one database read every 30 s."""
    key = (ctx.tenant.id, str(ctx.principal.user_id))
    now = time.monotonic()
    with _nav_lock:
        hit = _nav_cache.get(key)
        if hit is not None and now - hit[0] < NAV_TTL_S:
            return hit[1]
    # fast-reads (30 Dec 2026): whether follow-ups are on does not depend on the counts: read beside them (it swallows its own failure, as before)
    counts, followups = side_reads.together(lambda: _repo(runtime).nav_counts(ctx.principal.token, ctx.tenant.id), lambda: _followups_on(runtime, ctx))
    raw = counts.value()
    if not isinstance(raw, dict):
        raise ApiError(502, "upstream_error", "The counts could not be read.")
    out = NavCountsOut.model_validate({**_rows_not_calls(runtime, ctx, raw), "followups_on": followups.value()}).model_dump(mode="json")
    with _nav_lock:
        if len(_nav_cache) >= _NAV_MAX:
            _nav_cache.clear()
        _nav_cache[key] = (now, out)
    return out


# ---------------------------------------------------------------------------------------------------------------------------------- the briefing's numbers (planner, 19 Nov 2026)
BRIEFING_TTL_S = 5.0
_briefing_cache: dict[tuple[str, uuid.UUID], tuple[float, dict[str, Any]]] = {}
_briefing_lock = threading.Lock()


def _forget_briefing(caller: str) -> None:
    with _briefing_lock:
        for key in [k for k in _briefing_cache if k[0] == caller]:
            del _briefing_cache[key]


admission.WRITE_HOOKS.append(_forget_briefing)


@router.get("/today/briefing", response_model=BriefingOut)
def get_today_briefing(ctx: AnyMember, runtime: RuntimeDep) -> dict[str, Any]:
    """The numbers of the briefing line in one small answer (under 1 KB), so the page can paint it before the big Today reads arrive: one counts read, kept 5 s per person and workspace, dropped when that person
    writes (a number changes the moment they act). Each by the caller's role; null = not known or not for you."""
    key = (admission.caller_key(f"Bearer {ctx.principal.token}".encode()), ctx.tenant.id)
    now = time.monotonic()
    with _briefing_lock:
        hit = _briefing_cache.get(key)
        if hit is not None and now - hit[0] < BRIEFING_TTL_S:
            return hit[1]
    raw = _repo(runtime).nav_counts(ctx.principal.token, ctx.tenant.id)
    if not isinstance(raw, dict):
        raise ApiError(502, "upstream_error", "The counts could not be read.")
    raw = _rows_not_calls(runtime, ctx, raw)
    out = BriefingOut.model_validate({k: raw.get(k) for k in BriefingOut.model_fields}).model_dump(mode="json")
    with _briefing_lock:
        if len(_briefing_cache) >= _NAV_MAX:
            _briefing_cache.clear()
        _briefing_cache[key] = (now, out)
    return out


# ---------------------------------------------------------------------------------------------------------------------------------- a switch per helper
# the helpers of the sidebar (agents/status keys) <-> the agent types with a real switch (migration 20261231170000); the others are features without a switch of their own yet
_AGENT_OF = {"main": "assistant", "researcher": "research", "requirement_analyst": "requirement"}
_KEY_OF = {v: k for k, v in _AGENT_OF.items()}
_NOT_BUILT = ("lead_finder", "quote_writer", "followup_desk", "order_desk")
OwnerOnly = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]


def _switch_items(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise ApiError(502, "upstream_error", "The switches could not be read.")
    real = {_KEY_OF[str(x["agent"])]: x for x in raw if isinstance(x, dict) and x.get("agent") in _KEY_OF}
    out = [{"agent": key, "enabled": bool(x["enabled"]), "can_switch": bool(x["can_switch"]), "reason_locked": x.get("reason_locked"), "done_today": int(x.get("done_today") or 0)}
           for key, x in real.items()]
    out += [{"agent": key, "enabled": True, "can_switch": False, "reason_locked": "not_built", "done_today": None} for key in _NOT_BUILT]
    return [AgentSwitchOut.model_validate(i).model_dump(mode="json") for i in out]


@router.get("/agents/switches", response_model=list[AgentSwitchOut])
def get_agent_switches(ctx: OwnerOrAdmin, runtime: RuntimeDep) -> list[dict[str, Any]]:
    """Each helper's own switch for this workspace (Owner, Admin). A helper switched off cannot start a run (the database checks it where every run starts)."""
    return _switch_items(_repo(runtime).agent_switches(ctx.principal.token, ctx.tenant.id))


@router.put("/agents/{agent}/switch", response_model=AgentSwitchOut)
def put_agent_switch(agent: str, body: AgentSwitchIn, ctx: OwnerOnly, runtime: RuntimeDep) -> dict[str, Any]:
    """Switch one helper on or off for this workspace (Owner). 404 for a helper that is not one of the sidebar's; 409 not_switchable for one without a switch of its own yet."""
    if agent in _NOT_BUILT:
        raise ApiError(409, "not_switchable", "This helper has no switch of its own yet.")
    if agent not in _AGENT_OF:
        from app.errors import not_found

        raise not_found()
    _repo(runtime).agent_switch_set(ctx.principal.token, ctx.tenant.id, _AGENT_OF[agent], body.enabled)
    items = _switch_items(_repo(runtime).agent_switches(ctx.principal.token, ctx.tenant.id))
    return next(i for i in items if i["agent"] == agent)
