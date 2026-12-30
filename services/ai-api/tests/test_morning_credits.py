"""The morning page's credits (30 Dec 2026): it was always null because _credits called .get() on the BalanceOut the pricing service returns. Now: the balance in whole credits, only for Owner and Admin,
never for a billing-exempt workspace or when that flag cannot be read; tested on the REAL return type."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.pricing.service import balance_out
from app.tenancy.models import Role
from app.today import routes as today_routes

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
RAW = {"owed_paise": 0, "balance_paise": 123456, "plan_id": "pay_per_use", "plan_name": "Pay as you go", "topup_available": True, "free_start_granted": True, "free_start_left_paise": 0, "included_minutes": 0,
       "included_minutes_left": 0, "rate_paise_per_minute": 300, "period_ends_at": None, "low_threshold_paise": 10000}


class RealShapedPricing:
    def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> Any:
        return balance_out(dict(RAW), exempt=exempt)   # the BalanceOut the real PricingService returns


def ctx(role: Role) -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=TENANT), role=role)


def dpdp(kind: str) -> Any:
    def lapse(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if kind == "fails":
            raise RuntimeError("down")
        return {"exempt": kind == "exempt"}

    return SimpleNamespace(repository=SimpleNamespace(lapse_status=lapse))


def test_the_real_balance_type_gives_whole_credits_for_owner_and_admin() -> None:
    for role in (Role.OWNER, Role.ADMIN):
        rt: Any = SimpleNamespace(pricing=RealShapedPricing(), dpdp=dpdp("paying"))
        assert today_routes._credits(rt, ctx(role)) == 1234   # 123456 paise -> 1234 credits, rounded down


@pytest.mark.parametrize("role", [Role.SALES, Role.VIEWER])
def test_roles_without_billing_see_nothing(role: Role) -> None:
    assert today_routes._credits(SimpleNamespace(pricing=RealShapedPricing(), dpdp=dpdp("paying")), ctx(role)) is None  # type: ignore[arg-type]


@pytest.mark.parametrize("flag", ["exempt", "fails"])
def test_an_exempt_workspace_or_an_unknown_flag_sees_nothing(flag: str) -> None:
    assert today_routes._credits(SimpleNamespace(pricing=RealShapedPricing(), dpdp=dpdp(flag)), ctx(Role.OWNER)) is None  # type: ignore[arg-type]


def test_no_billing_or_a_failing_balance_sees_nothing() -> None:
    class Failing:
        def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> Any:
            raise RuntimeError("wallet down")

    assert today_routes._credits(SimpleNamespace(pricing=None, dpdp=dpdp("paying")), ctx(Role.OWNER)) is None  # type: ignore[arg-type]
    assert today_routes._credits(SimpleNamespace(pricing=Failing(), dpdp=dpdp("paying")), ctx(Role.OWNER)) is None  # type: ignore[arg-type]
