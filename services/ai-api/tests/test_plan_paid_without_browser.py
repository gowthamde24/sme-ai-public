"""A first plan is granted when the browser never comes back (30 Nov 2026): the checkout writes its
order down, the provider's report settles it, an open order can be looked up at the provider, and
money that matches nothing is written down for the staff."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.admin.service import AdminService
from app.billing.cashfree import CashfreeBilling
from app.crm.repository import NotFoundError
from app.pricing.service import PricingService
from tests.fakes import TENANT_A, auth, make_client
from tests.test_admin_console import FakeAdmin
from tests.test_cashfree_billing import Cf, hook, provider, signed
from tests.test_pricing_v2_payments import PayRepo

URL = f"/v1/tenants/{TENANT_A.id}/billing"


def world(admin: Any = None) -> tuple[Any, PayRepo, Cf, CashfreeBilling]:
    repo = PayRepo()
    p, cf = provider()
    extra: dict[str, Any] = {} if admin is None else {"admin": AdminService(admin)}
    client, _ = make_client(
        pricing=PricingService(repo, p), billing=SimpleNamespace(provider=p, apply=lambda *a: None),
        billing_webhook=SimpleNamespace(token=lambda: "hook-token"), **extra)
    return client, repo, cf, p


def start(client: Any) -> str:
    made = client.post(f"{URL}/subscription-checkout", headers=auth("a_owner"),
                       json={"plan_id": "sales_assistant", "interval": "monthly"})
    assert made.status_code == 200, made.text
    return str(made.json()["order_id"])


def named(repo: PayRepo, name: str) -> list[Any]:
    return [args for call, args in repo.calls if call == name]


def report(client: Any, order_id: str) -> Any:
    body = hook("PAYMENT_SUCCESS_WEBHOOK", tags={"tenant_id": str(TENANT_A.id)})
    body["data"]["order"]["order_id"] = order_id
    headers, raw = signed(body)
    return client.post("/v1/webhooks/cashfree-billing", headers=dict(headers), content=raw)


def test_the_checkout_writes_its_order_down_with_the_total_before_anyone_pays() -> None:
    client, repo, cf, _ = world()
    order = start(client)
    [(recorded, plan, interval, total)] = named(repo, "plan_order_record")
    assert (recorded, plan, interval) == (order, "sales_assistant", "monthly")
    assert total == round(float(cf.made[order]["order_amount"]) * 100)


def test_the_providers_report_settles_it_without_the_browser() -> None:
    client, repo, _, _ = world()
    order = start(client)
    assert report(client, order).status_code == 200
    assert [a[0] for a in named(repo, "order_settle")] == [order]
    assert named(repo, "paid_unmatched") == []


def test_money_that_matches_no_order_is_written_down_and_not_sent_again_for_ever() -> None:
    client, repo, _, _ = world()

    def nothing(*a: Any, **k: Any) -> Any:
        raise NotFoundError("23503")

    repo.order_settle = nothing  # type: ignore[method-assign]
    assert report(client, "cf_unknown0001").status_code == 200
    assert named(repo, "paid_unmatched") == ["cf_unknown0001.5551234"]


def test_an_open_order_is_settled_only_when_the_provider_says_paid_for_exactly_it() -> None:
    client, repo, cf, _ = world()
    order = start(client)
    check = f"{URL}/orders/check"
    cf.order_status = "ACTIVE"
    unpaid = client.post(check, headers=auth("a_owner"))
    assert unpaid.json() == {"checked": 1, "settled": 0, "failed": 0}, unpaid.text
    cf.order_status = "PAID"
    amount = cf.made[order]["order_amount"]
    cf.made[order]["order_amount"] = 1.0
    assert client.post(check, headers=auth("a_owner")).json()["settled"] == 0, "another amount"
    cf.made[order]["order_amount"] = amount
    assert client.post(check, headers=auth("a_owner")).json()["settled"] == 1
    assert [a[0] for a in named(repo, "order_settle")] == [order]
    assert client.post(check, headers=auth("a_admin")).status_code == 403


def test_one_orders_trouble_does_not_stop_the_rest() -> None:
    client, repo, _, _ = world()
    first, second = start(client), start(client)
    real = repo.order_settle

    def flaky(token: str, tenant: Any, order_id: str, *a: Any) -> Any:
        if order_id == first:
            raise RuntimeError("down")
        return real(token, tenant, order_id, *a)

    repo.order_settle = flaky  # type: ignore[assignment, method-assign]
    repo.orders[second]["base"] = 0
    got = client.post(f"{URL}/orders/check", headers=auth("a_owner")).json()
    assert got == {"checked": 2, "settled": 1, "failed": 1}


@pytest.mark.parametrize("allowed", [True, False])
def test_staff_can_run_the_catch_up_and_others_cannot(allowed: bool) -> None:
    from app.admin.service import NotStaffError

    staff = FakeAdmin(None if allowed else NotStaffError("SM941"))
    staff.payments_check_start = lambda token: staff._go("check") or {"ok": True}  # type: ignore[attr-defined, func-returns-value]  # noqa: SLF001
    client, repo, _, _ = world(admin=staff)
    start(client)
    got = client.post("/v1/admin/money/payments-check", headers=auth("a_owner"))
    if allowed:
        assert got.json() == {"checked": 1, "settled": 1, "failed": 0}, got.text
    else:
        assert got.status_code == 403 and named(repo, "order_settle") == []
