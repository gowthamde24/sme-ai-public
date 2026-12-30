"""fast-reads 1b (30 Dec 2026): GET /billing/balance, GET /tenants/{id} and GET /nav-counts read their independent parts side by side. The answer must be EXACTLY the old one-after-another answer on the
same data; the old code is kept here verbatim (from cbc747ff) as the reference."""

# ruff: noqa: E501

from __future__ import annotations

import itertools
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.errors import ApiError
from app.pricing import routes as pricing_routes
from app.pricing.models import PaymentsDueOut
from app.pricing.payments_due import payments_due
from app.pricing.rent_outlook import rent_outlook
from app.pricing.service import balance_out
from app.tenancy import routes as tenancy_routes
from app.tenancy.models import Role, TenantPlanOut, TenantWithPlanOut
from app.tenancy.repository import Forbidden
from app.today import routes as today_routes
from app.today.models import NavCountsOut

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
NUMBER = {"monthly_price_paise": 49900, "paid_until": "2027-01-18T04:00:00+00:00", "renews": True}


def ctx(role: Role) -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok", user_id=uuid.uuid4()), tenant=SimpleNamespace(id=TENANT, name="Shop", slug="shop"), role=role)


def outcome(fn: Any, *args: Any) -> Any:
    try:
        got = fn(*args)
        return ("ok", got.model_dump(mode="json") if hasattr(got, "model_dump") else got)
    except Exception as exc:  # noqa: BLE001
        return ("error", type(exc).__name__, getattr(exc, "status", None), str(exc))


# ======================================================================================== balance
def old_balance(ctx: Any, runtime: Any) -> Any:
    """cbc747ff app/pricing/routes.py balance(), verbatim but for the module prefixes."""
    service = pricing_routes._service(runtime)
    known = pricing_routes._exempt_known(runtime, ctx.principal.token, ctx.tenant.id)
    exempt = known is True
    out = service.balance(ctx.principal.token, ctx.tenant.id, exempt=exempt)
    numbers = pricing_routes._numbers(runtime, ctx.principal.token, ctx.tenant.id)
    if numbers is not None:
        for key, value in rent_outlook(numbers, out.balance_paise, exempt=exempt, owed_paise=out.owed_paise).items():
            setattr(out, key, value)
    if ctx.role in (Role.OWNER, Role.ADMIN) and getattr(getattr(runtime, "number_listing", None), "rent_rows", None) is not None:
        lines = [] if exempt or known is None else pricing_routes._channels(runtime, ctx.principal.token, ctx.tenant.id)
        out.payments_due = PaymentsDueOut.model_validate(payments_due(None if known is None else numbers, lines, out.balance_paise, exempt=exempt, owed_paise=out.owed_paise))
    return out


class Pricing:
    def __init__(self, paise: int, fails: bool = False, owed: int = 0) -> None:
        self.paise, self.fails, self.owed = paise, fails, owed

    def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> Any:
        if self.fails:
            raise RuntimeError("down")
        return balance_out({"owed_paise": self.owed, "balance_paise": self.paise, "plan_id": "pay_per_use", "plan_name": "Pay as you go", "topup_available": True, "free_start_granted": True, "free_start_left_paise": 0, "included_minutes": 0, "included_minutes_left": 0, "rate_paise_per_minute": 300, "period_ends_at": None, "low_threshold_paise": 10000}, exempt=exempt)


class Listing:
    def __init__(self, fails: bool = False) -> None:
        self.fails = fails

    def rent_rows(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        if self.fails:
            raise RuntimeError("rows down")
        return [dict(NUMBER)]


class Lines:
    def __init__(self, fails: bool = False) -> None:
        self.fails = fails

    def overview(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if self.fails:
            raise RuntimeError("lines down")
        return {"extra": [{"key": "line_2", "monthly_price_paise": 19900, "paid_until": "2027-01-10T04:00:00+00:00", "renews": True}, "junk"]}


def dpdp(kind: str) -> Any:
    if kind == "none":
        return None
    def lapse(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if kind == "fails":
            raise RuntimeError("lapse down")
        return {"exempt": kind == "exempt"}
    return SimpleNamespace(repository=SimpleNamespace(lapse_status=lapse))


BALANCE_CASES = list(itertools.product([Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER], ["paying", "exempt", "fails", "none"], ["rows", "rows_fail", "no_listing"], ["lines", "lines_fail", "no_lines"], [(8850, 0), (0, 5000), (None, 0)]))


@pytest.mark.parametrize(("role", "exempt_kind", "listing_kind", "lines_kind", "money"), BALANCE_CASES)
def test_balance_is_the_same_as_the_old_one_after_another_code(role: Role, exempt_kind: str, listing_kind: str, lines_kind: str, money: tuple[int | None, int]) -> None:
    def build() -> Any:
        paise, owed = money
        return SimpleNamespace(
            pricing=Pricing(paise or 0, fails=paise is None, owed=owed),
            dpdp=dpdp(exempt_kind),
            number_listing=None if listing_kind == "no_listing" else Listing(fails=listing_kind == "rows_fail"),
            extra_lines=None if lines_kind == "no_lines" else Lines(fails=lines_kind == "lines_fail"),
        )

    assert outcome(pricing_routes.balance, ctx(role), build()) == outcome(old_balance, ctx(role), build())


def test_the_balance_case_really_carries_payments_and_rent() -> None:
    body = pricing_routes.balance(ctx(Role.OWNER), SimpleNamespace(pricing=Pricing(8850), dpdp=dpdp("paying"), number_listing=Listing(), extra_lines=Lines())).model_dump(mode="json")  # type: ignore[arg-type]
    assert body["next_rent_paise"] == 49900 and body["payments_due"] is not None


# ======================================================================================== tenant
def old_get_tenant(ctx: Any, runtime: Any) -> TenantWithPlanOut:
    plan = runtime.repository.get_plan(ctx.principal.token, ctx.tenant.id)
    assistant_name = runtime.repository.get_assistant_name(ctx.principal.token, ctx.tenant.id)
    return TenantWithPlanOut(assistant_name=assistant_name, id=ctx.tenant.id, name=ctx.tenant.name, slug=ctx.tenant.slug, role=ctx.role, plan=plan.plan, workspace_limit=plan.workspace_limit, trial_started_at=plan.trial_started_at)


class TenantRepo:
    def __init__(self, plan: str, name: str) -> None:
        self.plan, self.name = plan, name

    def get_plan(self, token: str, tenant_id: uuid.UUID) -> TenantPlanOut:
        if self.plan == "gone":
            raise Forbidden("no tenant row")
        if self.plan == "down":
            raise RuntimeError("plan down")
        return TenantPlanOut(plan=self.plan, workspace_limit=3, trial_started_at=datetime(2026, 12, 1, tzinfo=UTC))

    def get_assistant_name(self, token: str, tenant_id: uuid.UUID) -> str | None:
        if self.name == "down":
            raise RuntimeError("name down")
        return None if self.name == "none" else self.name


@pytest.mark.parametrize(("role", "plan", "name"), list(itertools.product(list(Role), ["growth", "free_trial", "gone", "down"], ["Meera", "none", "down"])))
def test_tenant_is_the_same_as_the_old_one_after_another_code(role: Role, plan: str, name: str) -> None:
    rt = SimpleNamespace(repository=TenantRepo(plan, name))
    assert outcome(tenancy_routes.get_tenant, ctx(role), rt) == outcome(old_get_tenant, ctx(role), rt)


# ======================================================================================== nav-counts (the cache is cleared before every call: the read itself is compared)
def old_nav_counts_uncached(ctx: Any, runtime: Any) -> dict[str, Any]:
    raw = today_routes._repo(runtime).nav_counts(ctx.principal.token, ctx.tenant.id)
    if not isinstance(raw, dict):
        raise ApiError(502, "upstream_error", "The counts could not be read.")
    return NavCountsOut.model_validate({**today_routes._rows_not_calls(runtime, ctx, raw), "followups_on": today_routes._followups_on(runtime, ctx)}).model_dump(mode="json")


def nav_raw(needs: int | None) -> dict[str, Any]:
    return {"needs_you": needs, "prospects_needing_owner": 0, "new_leads": 1, "live_calls": 0, "unread_chats": 2, "followups_due": 0, "visits_today": 1, "quotes_waiting": 0, "ai_team_working": 0, "call_minutes": None, "ai_usage": None, "plan": "growth", "as_of": "2026-12-30T01:00:00+00:00"}


class NavToday:
    def __init__(self, raw: Any, fails: bool = False) -> None:
        self.raw, self.fails = raw, fails

    def nav_counts(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.fails:
            raise RuntimeError("counts down")
        return dict(self.raw) if isinstance(self.raw, dict) else self.raw

    def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
        return {"cards": {"waiting": 2, "money_held_paise": 0, "orders_open": 0}, "needs_you": [], "recent": []}


class Followups:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def due_candidates(self, token: str, tenant_id: uuid.UUID, *, after: Any, limit: int, scan_max: int) -> Any:
        if self.kind == "fails":
            raise RuntimeError("due down")
        return SimpleNamespace(policy_in_force=self.kind == "on")


@pytest.mark.parametrize(("role", "raw", "followups", "counts_fail"), list(itertools.product(list(Role), [nav_raw(0), nav_raw(1), nav_raw(3), nav_raw(None), ["not a dict"]], ["on", "off", "fails", "none"], [False, True])))
def test_nav_counts_are_the_same_as_the_old_one_after_another_code(role: Role, raw: Any, followups: str, counts_fail: bool) -> None:
    def build() -> Any:
        return SimpleNamespace(today=NavToday(raw, fails=counts_fail), followups=None if followups == "none" else Followups(followups), calls=None)

    c = ctx(role)
    today_routes._nav_cache.clear()
    new = outcome(today_routes.get_nav_counts, c, build())
    today_routes._nav_cache.clear()
    old = outcome(old_nav_counts_uncached, c, build())
    assert new == old


@pytest.mark.parametrize("repeats", [None, 0, 2])
def test_a_database_that_already_counts_the_repeats_is_used_as_is_and_today_summary_is_not_read_again(repeats: int | None) -> None:
    class Counting(NavToday):
        summaries = 0

        def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
            Counting.summaries += 1
            return super().today_summary(token, tenant_id)

    raw = {**nav_raw(5), "visit_repeats": repeats}   # the database keeps needs_you gross and adds the repeats
    today_routes._nav_cache.clear()
    body = today_routes.get_nav_counts(ctx(Role.OWNER), SimpleNamespace(today=Counting(raw), followups=None, calls=None))  # type: ignore[arg-type]
    assert Counting.summaries == 0
    assert body["visit_repeats"] == repeats and body["needs_you"] == (5 if repeats is None else 5 - repeats)


def test_the_new_api_on_the_new_database_gives_the_same_badge_as_the_old_api_on_the_old_database() -> None:
    """Old database: no key, the API re-reads Today and finds 2 repeats among 5 waiting. New database: needs_you 5 (gross) and visit_repeats 2. Both badges: 3."""
    asked = [uuid.UUID(f"4444444{i}-4444-4444-8444-444444444444") for i in range(3)]

    class OldDb(NavToday):
        def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
            rows = [{"kind": "visit_requested", "id": str(c), "customer": "A caller", "city": None, "agent": "followup_desk", "ref": "2026-12-31T10:00", "amount_paise": None, "at": "2026-12-30T01:00:00+00:00", "target": {"type": "phone_call", "id": str(c)}} for c in asked]
            return {"cards": {"waiting": 5, "money_held_paise": 0, "orders_open": 0}, "needs_you": rows, "recent": []}

    class SameCaller:
        def same_callers(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
            return dict.fromkeys(ids, "caller 1")

    today_routes._nav_cache.clear()
    old_db = today_routes.get_nav_counts(ctx(Role.OWNER), SimpleNamespace(today=OldDb(nav_raw(5)), followups=None, calls=SameCaller()))  # type: ignore[arg-type]
    today_routes._nav_cache.clear()
    new_db = today_routes.get_nav_counts(ctx(Role.OWNER), SimpleNamespace(today=NavToday({**nav_raw(5), "visit_repeats": 2}), followups=None, calls=None))  # type: ignore[arg-type]
    assert old_db["needs_you"] == new_db["needs_you"] == 3 and old_db["visit_repeats"] == new_db["visit_repeats"] == 2


def test_with_the_databases_repeats_the_badge_is_net_even_when_todays_read_would_fail() -> None:
    """Review of #1868: with a gross needs_you and visit_repeats from the database, this API subtracts without the second read, so a failing Today read can never leave the badge one too high."""
    class Failing(NavToday):
        def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
            raise RuntimeError("today down")

    today_routes._nav_cache.clear()
    body = today_routes.get_nav_counts(ctx(Role.OWNER), SimpleNamespace(today=Failing({**nav_raw(5), "visit_repeats": 1}), followups=None, calls=None))  # type: ignore[arg-type]
    assert body["needs_you"] == 4 and body["visit_repeats"] == 1
