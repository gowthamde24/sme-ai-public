"""Staff console account requests (app/admin/console_accounts.py, PR-8): the switch, the bodies, the database's refusals, and the money rule: the staff plan cancel makes EXACTLY the same provider
call as the shop's own cancel (same method, same arguments, at_period_end=True, once). Fakes only: no database, no provider. The rules themselves are pgTAP 427."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, cast

import httpx
import pytest

from app.admin.plus import (
    AdminPlusService,
    ConfirmMismatchError,
    NotAllowedTargetError,
    NothingToChangeError,
)
from app.pricing.service import PricingService
from tests.fakes import TENANT_A, auth, make_client
from tests.test_admin_plus import FakePlus
from tests.test_pricing_v2_payments import PayRepo, razorpay

T = TENANT_A.id
U = uuid.UUID(int=7)
R = uuid.UUID(int=9)
OK = {"reason_code": "customer_asked", "reason_text": "The owner asked on ticket 5521"}
SHOP = f"/v1/tenants/{T}/billing/plan/cancel"
STAFF = f"/v1/admin/businesses/{T}/plan/cancel"
BALANCE = {"balance_paise": 155000, "plan_id": "sales_assistant", "plan_name": "Pro", "subscription": {"status": "active", "cancel_at_period_end": True}}


class RecordingProvider:
    """A provider that writes down every call it gets (method, reference, keyword arguments)."""
    name = "razorpay"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def cancel_subscription(self, reference: str, *, at_period_end: bool, now: datetime) -> None:
        self.calls.append(("cancel_subscription", reference, {"at_period_end": at_period_end}))


def world(provider: Any = None, *, fail: Exception | None = None, actions: bool = True, pricing: bool = True) -> tuple[Any, FakePlus, PayRepo]:
    plus = FakePlus(fail)
    plus.answer = {**BALANCE, "provider": "razorpay", "provider_ref": "sub_XYZ789"}   # what public.admin_plan_cancel answers, like pricing_cancel
    repo = PayRepo()
    client, _ = make_client(admin_plus=AdminPlusService(plus), admin_actions=actions,  # type: ignore[arg-type]
                            pricing=PricingService(repo, cast(Any, provider or RecordingProvider())) if pricing else None)
    return client, plus, repo


def test_switch_off_means_the_routes_do_not_exist() -> None:
    client, plus, _ = world(actions=False)
    h = auth("a_owner")
    body = {**OK, "confirm": "x"}
    for path, json in ((STAFF, body), (f"/v1/admin/businesses/{T}/deletion/{R}/cancel", body), (f"/v1/admin/businesses/{T}/people/{U}/remove", body),
                       (f"/v1/admin/businesses/{T}/owner", {**OK, "new_owner": str(U), "old_owner": str(R), "confirm_name": "x", "confirm_word": "OWNER"})):
        assert client.post(path, json=json, headers=h).status_code == 404, path
    assert plus.calls == []


def test_the_staff_cancel_makes_exactly_the_shops_provider_call() -> None:
    shop_provider, staff_provider = RecordingProvider(), RecordingProvider()
    shop, _, _ = world(shop_provider)
    staff, plus, _ = world(staff_provider)
    assert shop.post(SHOP, headers=auth("a_owner")).status_code == 200
    r = staff.post(STAFF, json={**OK, "confirm": "CANCEL"}, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert plus.calls == [("admin_plan_cancel", {"p_tenant_id": str(T), "p_reason_code": "customer_asked", "p_reason_text": OK["reason_text"], "p_confirm": "CANCEL"})]
    assert staff_provider.calls == [("cancel_subscription", "sub_XYZ789", {"at_period_end": True})]   # once, at the end of the paid period
    assert staff_provider.calls == shop_provider.calls   # the same method, the same arguments
    assert "sub_XYZ789" not in r.text and "provider" not in r.json()   # the reference is never shown
    assert r.json()["subscription"]["cancel_at_period_end"] is True


def test_the_staff_cancel_sends_the_same_request_to_razorpay() -> None:
    seen: dict[str, list[str]] = {"shop": [], "staff": []}

    def recorder(key: str) -> Any:
        def handler(r: httpx.Request) -> httpx.Response:
            seen[key].append(f"{r.method} {r.url.path} {r.content.decode()}")
            return httpx.Response(200, json={"status": "cancelled"})
        return handler

    shop, _, _ = world(razorpay(recorder("shop")))
    staff, _, _ = world(razorpay(recorder("staff")))
    assert shop.post(SHOP, headers=auth("a_owner")).status_code == 200
    assert staff.post(STAFF, json={**OK, "confirm": "CANCEL"}, headers=auth("a_owner")).status_code == 200
    assert len(seen["staff"]) == 1 and seen["staff"] == seen["shop"]
    assert seen["staff"][0].startswith("POST /v1/subscriptions/sub_XYZ789/cancel")


def test_a_refused_cancel_tells_the_provider_nothing() -> None:
    provider = RecordingProvider()
    client, _, _ = world(provider, fail=NothingToChangeError("SM904"))
    r = client.post(STAFF, json={**OK, "confirm": "CANCEL"}, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (409, "already")
    assert provider.calls == []


def test_another_providers_subscription_is_not_sent_to_this_one() -> None:
    provider = RecordingProvider()
    client, plus, _ = world(provider)
    plus.answer = {**BALANCE, "provider": "fake", "provider_ref": "sub_fake_1"}
    assert client.post(STAFF, json={**OK, "confirm": "CANCEL"}, headers=auth("a_owner")).status_code == 200
    assert provider.calls == []   # exactly what the shop's own cancel does


def test_without_the_provider_objects_nothing_is_cancelled() -> None:
    client, plus, _ = world(pricing=False)
    r = client.post(STAFF, json={**OK, "confirm": "CANCEL"}, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (503, "billing_unavailable")
    assert plus.calls == []


def test_the_other_three_send_what_the_database_checks() -> None:
    client, plus, _ = world()
    h = auth("a_owner")
    plus.answer = {"status": "cancelled"}
    r = client.post(f"/v1/admin/businesses/{T}/deletion/{R}/cancel", json={**OK, "confirm": "CANCEL-DELETION"}, headers=h)
    assert r.status_code == 200 and r.json() == {"deletion": {"status": "cancelled"}}
    assert plus.calls[-1] == ("admin_deletion_cancel", {"p_tenant_id": str(T), "p_request_id": str(R), "p_reason_code": "customer_asked", "p_reason_text": OK["reason_text"], "p_confirm": "CANCEL-DELETION"})
    plus.answer = {"removed": True, "invitations_revoked": 1}
    assert client.post(f"/v1/admin/businesses/{T}/people/{U}/remove", json={**OK, "confirm": "r***@example.com"}, headers=h).json()["removed"] is True
    assert plus.calls[-1] == ("admin_member_remove", {"p_tenant_id": str(T), "p_user_id": str(U), "p_reason_code": "customer_asked", "p_reason_text": OK["reason_text"], "p_confirm": "r***@example.com"})
    body = {"reason_code": "support_ticket", "reason_text": "Verified on ticket 7781 with the GST papers", "new_owner": str(U), "old_owner": str(R), "remove_old": True,
            "confirm_name": "Sri Lakshmi Sarees", "confirm_word": "OWNER"}
    plus.answer = {"old_owner_now": "removed"}
    assert client.post(f"/v1/admin/businesses/{T}/owner", json=body, headers=h).status_code == 200
    assert plus.calls[-1] == ("admin_owner_change", {"p_tenant_id": str(T), "p_new_owner": str(U), "p_old_owner": str(R), "p_remove_old": True, "p_reason_code": "support_ticket",
                                                     "p_reason_text": body["reason_text"], "p_confirm_name": "Sri Lakshmi Sarees", "p_confirm_word": "OWNER"})
    n = len(plus.calls)
    for bad in ({**body, "reason_text": "ticket 7781"}, {**body, "new_owner": "not-a-uuid"}, {**body, "extra": 1}, {k: v for k, v in body.items() if k != "confirm_word"}):
        assert client.post(f"/v1/admin/businesses/{T}/owner", json=bad, headers=h).status_code == 422
    assert client.post(f"/v1/admin/businesses/{T}/people/not-a-uuid/remove", json={**OK, "confirm": "x"}, headers=h).status_code == 422
    assert len(plus.calls) == n   # a bad body never reaches the database


@pytest.mark.parametrize(("err", "status", "code"), [(ConfirmMismatchError("SM901"), 422, "confirm_mismatch"), (NotAllowedTargetError("SM907"), 409, "not_allowed_target"),
                                                     (NothingToChangeError("SM904"), 409, "already")])
def test_the_databases_refusals_become_clear_api_errors(err: Exception, status: int, code: str) -> None:
    client, _, _ = world(fail=err)
    got = client.post(f"/v1/admin/businesses/{T}/people/{U}/remove", json={**OK, "confirm": "x"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (status, code)
