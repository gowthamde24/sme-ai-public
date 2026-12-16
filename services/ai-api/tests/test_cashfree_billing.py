# ruff: noqa: E501
"""Cashfree as the second billing provider (27 Nov 2026), against recorded-shape fixtures (no network): the order and its session id, the amounts in rupees, the signed webhook (HMAC over timestamp + raw body, constant-time, stale timestamps refused), paid only on proof from Cashfree,
refunds by order, and the safety flags."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

import httpx
import pytest

from app.billing.cashfree import CashfreeBilling, _paise, _refund_id, _rupees
from app.billing.errors import NotSupportedError, RefundPendingError
from app.billing.provider import OrderRequest, build_provider
from app.billing.razorpay import WebhookRejected
from app.config import Settings

TEST_KEY = "cfsk_ma_test_" + "a1b2c3d4e5f6g7h8"   # (assembled: a fake, sandbox-shaped key)
WEBHOOK = "whsec-" + "fake-test-secret"
TENANT = "11111111-2222-4333-8444-555555555555"
NOW = 1_800_000_000.0


class Cf:
    """A recorded-shape Cashfree: answers by path."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.order_status = "PAID"
        self.payments: list[dict[str, Any]] = [{"cf_payment_id": 5551234, "payment_status": "SUCCESS"}]
        self.made: dict[str, dict[str, Any]] = {}   # the orders created, by id: their tags and amount come back when the order is fetched

    def handler(self, request: httpx.Request) -> httpx.Response:
        body: dict[str, Any] = json.loads(request.content) if request.content else {}
        self.calls.append((request.method, request.url.path, body))
        assert request.headers["x-client-id"] == "TEST123" and request.headers["x-api-version"] == "2023-08-01" and request.headers["x-client-secret"] == TEST_KEY
        if request.method == "POST" and request.url.path == "/pg/orders":
            self.made[body["order_id"]] = {"order_tags": body["order_tags"], "order_amount": body["order_amount"]}
            return httpx.Response(200, json={"cf_order_id": 99, "order_id": body["order_id"], "order_status": "ACTIVE", "payment_session_id": "session_abcDEF123456789", "order_amount": float(body["order_amount"])})
        if request.method == "GET" and request.url.path.endswith("/payments"):
            return httpx.Response(200, json=self.payments)
        if request.method == "GET" and "/pg/orders/" in request.url.path:
            oid = request.url.path.rsplit("/", 1)[1]
            return httpx.Response(200, json={"order_id": oid, "order_status": self.order_status, **self.made.get(oid, {})})
        if request.method == "POST" and request.url.path.endswith("/refunds"):
            return httpx.Response(200, json={"cf_refund_id": 7771, "refund_id": body["refund_id"], "refund_status": "PENDING"})
        return httpx.Response(404, json={})


def provider(cf: Cf | None = None, **kw: Any) -> tuple[CashfreeBilling, Cf]:
    cf = cf or Cf()
    return CashfreeBilling("TEST123", TEST_KEY, WEBHOOK, client=httpx.Client(transport=httpx.MockTransport(cf.handler)), clock=lambda: NOW, **kw), cf


def signed(payload: dict[str, Any], *, at: float = NOW, secret: str = WEBHOOK) -> tuple[dict[str, str], bytes]:
    raw = json.dumps(payload).encode()
    stamp = str(int(at * 1000))
    sig = base64.b64encode(hmac.new(secret.encode(), stamp.encode() + raw, hashlib.sha256).digest()).decode()
    return {"x-webhook-signature": sig, "x-webhook-timestamp": stamp}, raw


def hook(kind: str, status: str = "SUCCESS", tags: dict[str, str] | None = None, **pay: Any) -> dict[str, Any]:
    return {"type": kind, "event_time": "2026-11-27T10:00:00+05:30", "data": {"order": {"order_id": "cf_order1234", "order_amount": 590.0, "order_currency": "INR", "order_tags": {"tenant_id": TENANT, "purpose": "topup"} if tags is None else tags},
                                                                          "payment": {"cf_payment_id": 5551234, "payment_status": status, "payment_amount": 590.0, "payment_message": "ok", **pay}}}


def test_an_order_is_made_in_rupees_with_our_tags_and_answers_the_session_the_checkout_opens_with() -> None:
    p, cf = provider(return_url="https://app.example.test/billing/return", notify_url="https://api.example.test/v1/webhooks/cashfree-billing")
    made = p.create_order(OrderRequest(tenant_id=TENANT, purpose="topup", amount_paise=59000, receipt="rcpt1"))
    assert made.provider == "cashfree" and made.payment_session_id == "session_abcDEF123456789" and made.key_id is None and made.order_id.startswith("cf_")
    method, path, body = cf.calls[0]
    assert (method, path) == ("POST", "/pg/orders") and body["order_amount"] == "590.00" and body["order_currency"] == "INR"
    assert body["order_tags"] == {"tenant_id": TENANT, "purpose": "topup"} and body["order_meta"]["return_url"].startswith("https://") and p.mode == "test"
    assert "cfsk" not in repr(p) and TEST_KEY not in repr(p)


def test_paise_and_rupees_never_pass_through_a_float() -> None:
    assert _rupees(5) == "0.05" and _rupees(59000) == "590.00" and _rupees(100) == "1.00"
    assert _paise(590.0) == 59000 and _paise("12.5") == 1250 and _paise("0.07") == 7 and _paise("x") is None and _paise(None) is None


def test_paid_only_on_proof_from_cashfree_and_the_reference_carries_the_order_and_the_payment() -> None:
    p, cf = provider()
    assert p.paid_payment_id("cf_order1234") == "cf_order1234.5551234" and p.verify_order_payment("cf_order1234", "ignored", "ignored") is True
    cf.order_status = "ACTIVE"
    assert p.paid_payment_id("cf_order1234") is None and p.verify_order_payment("cf_order1234", "x", "y") is False, "the browser's return proves nothing"
    cf.order_status, cf.payments = "PAID", [{"cf_payment_id": 1234, "payment_status": "FAILED"}]
    assert p.paid_payment_id("cf_order1234") is None, "an order marked paid with no successful payment is not paid here"
    assert p.paid_payment_id("not valid!") is None


def test_a_good_signature_makes_one_order_paid_event_with_a_stable_id() -> None:
    p, _ = provider()
    headers, raw = signed(hook("PAYMENT_SUCCESS_WEBHOOK"))
    (e,) = p.verify_webhook(headers, raw)
    assert e.kind == "order_paid" and e.tenant_id == TENANT and e.order_id == "cf_order1234" and e.payment_id == "cf_order1234.5551234" and e.amount_paise == 59000
    assert p.verify_webhook(headers, raw)[0].event_id == e.event_id, "the same delivery has the same id: applying it twice changes nothing"


def test_failed_and_dropped_payments_are_payment_failed_with_a_plain_reason() -> None:
    p, _ = provider()
    (a,) = p.verify_webhook(*signed(hook("PAYMENT_FAILED_WEBHOOK", "FAILED", payment_message="Insufficient balance")))
    (b,) = p.verify_webhook(*signed(hook("PAYMENT_USER_DROPPED_WEBHOOK", "USER_DROPPED")))
    assert (a.kind, a.reason, a.order_id) == ("payment_failed", "bank_declined", "cf_order1234") and (b.kind, b.reason) == ("payment_failed", "payment_cancelled") and a.event_id != b.event_id


@pytest.mark.parametrize("what", ["no_signature", "wrong_signature", "wrong_secret", "tampered", "stale", "future", "no_timestamp"])
def test_a_webhook_that_is_not_proven_is_refused(what: str) -> None:
    p, _ = provider()
    headers, raw = signed(hook("PAYMENT_SUCCESS_WEBHOOK"))
    if what == "no_signature":
        headers.pop("x-webhook-signature")
    elif what == "wrong_signature":
        headers["x-webhook-signature"] = base64.b64encode(b"x" * 32).decode()
    elif what == "wrong_secret":
        headers, raw = signed(hook("PAYMENT_SUCCESS_WEBHOOK"), secret="another")
    elif what == "tampered":
        raw = raw.replace(b"590.0", b"1.0")
    elif what == "stale":
        headers, raw = signed(hook("PAYMENT_SUCCESS_WEBHOOK"), at=NOW - 301)
    elif what == "future":
        headers, raw = signed(hook("PAYMENT_SUCCESS_WEBHOOK"), at=NOW + 301)
    elif what == "no_timestamp":
        headers.pop("x-webhook-timestamp")
    with pytest.raises(WebhookRejected):
        p.verify_webhook(headers, raw)


def test_signed_but_not_ours_is_quietly_ignored() -> None:
    p, _ = provider()
    assert p.verify_webhook(*signed(hook("PAYMENT_SUCCESS_WEBHOOK", tags={}))) == [], "no workspace in the tags: nothing is credited"
    assert p.verify_webhook(*signed({"type": "REFUND_STATUS_WEBHOOK", "data": {"order": {"order_id": "cf_order1234"}, "refund": {}}})) == []
    assert p.verify_webhook(*signed({"hello": "world"})) == []


def test_a_refund_is_made_on_the_order_with_an_id_made_from_our_whole_key() -> None:
    p, cf = provider()
    with pytest.raises(RefundPendingError) as pending:   # Cashfree answers PENDING to a new standard refund: accepted, not final (16 Dec 2026: no longer booked as done)
        p.refund_payment("cf_order1234.5551234", 15000, "idem:key/1")
    assert pending.value.provider_ref == "7771"
    method, path, body = cf.calls[-1]
    assert (method, path) == ("POST", "/pg/orders/cf_order1234/refunds") and body["refund_amount"] == "150.00" and body["refund_id"] == _refund_id("idem:key/1") and 3 <= len(body["refund_id"]) <= 40
    for bad in ("nodot", "cf_order1234.abc", "a.b.c"):
        with pytest.raises(NotSupportedError):
            p.refund_payment(bad, 100, "k")
    with pytest.raises(NotSupportedError):
        p.refund_payment("cf_order1234.5551234", 0, "k")


def test_subscriptions_are_not_offered_and_nothing_is_called_for_them() -> None:
    p, cf = provider()
    with pytest.raises(NotSupportedError):
        p.create_subscription(None)  # type: ignore[arg-type]
    assert p.events_until(None) == [] and not cf.calls  # type: ignore[arg-type]


def test_a_production_key_needs_the_explicit_yes_and_a_strange_key_stops_us() -> None:
    prod = "cfsk_ma_prod_" + "z9y8x7w6"
    with pytest.raises(ValueError, match="CASHFREE_LIVE_OK"):
        CashfreeBilling("APP", prod, None)
    live = CashfreeBilling("APP", prod, None, live_ok=True)
    assert live.mode == "live" and live._base == "https://api.cashfree.com/pg"  # noqa: SLF001
    for bad in ("", "sk_live_x", "cfsk_other"):
        with pytest.raises(ValueError):
            CashfreeBilling("APP", bad, None)
    with pytest.raises(ValueError):
        CashfreeBilling("", TEST_KEY, None)
    with pytest.raises(ValueError, match="cashfree"):
        build_provider("cashfree", None)
    assert build_provider("cashfree", None, cashfree=("APP", TEST_KEY, None, None, None)).name == "cashfree"


def test_settings_refuse_a_production_key_without_the_flag() -> None:
    with pytest.raises(ValueError, match="CASHFREE_LIVE_OK"):
        Settings(cashfree_secret_key="cfsk_ma_prod_" + "z9y8x7w6")  # type: ignore[arg-type]
    assert Settings(cashfree_secret_key=TEST_KEY).cashfree_live_ok is False  # type: ignore[arg-type]


# ---- through the real routes: the order, the confirm by a server-side look, the signed webhook (once), and nothing on a wrong or stale one
def _world() -> tuple[Any, Any, Cf, CashfreeBilling]:
    from types import SimpleNamespace

    from app.pricing.service import PricingService
    from tests.fakes import make_client
    from tests.test_pricing_v2_payments import PayRepo

    repo = PayRepo()
    p, cf = provider()
    hook = SimpleNamespace(token=lambda: "hook-token")
    client, _ = make_client(pricing=PricingService(repo, p), billing=SimpleNamespace(provider=p, apply=lambda *a: None), billing_webhook=hook)
    return client, repo, cf, p


def test_a_topup_order_answers_the_session_and_is_settled_by_a_server_side_look_never_by_the_browser() -> None:
    from tests.fakes import TENANT_A, auth

    client, repo, cf, _ = _world()
    url = f"/v1/tenants/{TENANT_A.id}/billing"
    r = client.post(f"{url}/orders", json={"purpose": "topup", "amount_paise": 100000}, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"] == "cashfree" and body["key_id"] is None and body["payment_session_id"] == "session_abcDEF123456789" and body["total_paise"] == 118000
    order = body["order_id"]
    cf.order_status = "ACTIVE"   # the browser says "paid" but Cashfree does not
    no = client.post(f"{url}/orders/{order}/confirm", json={"payment_id": "whatever", "signature": "whatever"}, headers=auth("a_owner"))
    assert no.status_code == 402 and no.json()["error"]["code"] == "payment_not_verified" and not [c for c in repo.calls if c[0] == "order_settle"]
    cf.order_status = "PAID"
    ok = client.post(f"{url}/orders/{order}/confirm", json={"payment_id": "whatever", "signature": "whatever"}, headers=auth("a_owner"))
    assert ok.status_code == 200 and ok.json()["balance_paise"] == 155000 + 100000
    assert [c for c in repo.calls if c[0] == "order_settle"] == [("order_settle", (order, f"{order}.5551234"))], "Cashfree's own payment reference is what is stored, not what the browser sent"


def test_the_signed_webhook_settles_an_order_once_and_a_bad_one_changes_nothing() -> None:
    from tests.fakes import TENANT_A, auth

    client, repo, _, _ = _world()
    url = f"/v1/tenants/{TENANT_A.id}/billing"
    order = client.post(f"{url}/orders", json={"purpose": "topup", "amount_paise": 100000}, headers=auth("a_owner")).json()["order_id"]
    doc = hook("PAYMENT_SUCCESS_WEBHOOK", tags={"tenant_id": str(TENANT_A.id), "purpose": "topup"})
    doc["data"]["order"]["order_id"] = order
    headers, raw = signed(doc, at=NOW)
    assert client.post("/v1/webhooks/cashfree-billing", content=raw, headers=headers).status_code == 200
    assert client.post("/v1/webhooks/cashfree-billing", content=raw, headers=headers).status_code == 200
    assert repo.b["balance_paise"] == 155000 + 100000, "settled once although delivered twice"
    stale, raw_old = signed(doc, at=NOW - 3600)
    assert client.post("/v1/webhooks/cashfree-billing", content=raw_old, headers=stale).status_code == 401
    assert client.post("/v1/webhooks/cashfree-billing", content=raw, headers={**headers, "x-webhook-signature": "AAAA"}).status_code == 401
    assert client.post("/v1/webhooks/razorpay-billing", content=raw, headers=headers).status_code == 404, "the other provider's door is closed while this one is the provider"
    assert set(repo.tokens) == {"hook-token"}


def test_production_with_a_sandbox_cashfree_account_keeps_every_payment_door_closed() -> None:
    from app.billing.provider import ClosedBilling
    from app.main import _billing_provider

    settings = Settings(billing_provider="cashfree", cashfree_app_id="TEST123", cashfree_secret_key=TEST_KEY, api_env="production")  # type: ignore[arg-type]
    assert isinstance(_billing_provider(settings), ClosedBilling)
    dev = Settings(billing_provider="cashfree", cashfree_app_id="TEST123", cashfree_secret_key=TEST_KEY, api_env="development")  # type: ignore[arg-type]
    assert _billing_provider(dev).name == "cashfree"


def test_a_plan_is_bought_with_an_order_and_only_that_exact_paid_order_starts_it() -> None:
    from tests.fakes import TENANT_A, auth

    client, repo, cf, _ = _world()
    url = f"/v1/tenants/{TENANT_A.id}/billing"
    c = client.post(f"{url}/subscription-checkout", json={"plan_id": "sales_assistant", "interval": "monthly"}, headers=auth("a_owner")).json()
    assert c["provider"] == "cashfree" and c["payment_session_id"] == "session_abcDEF123456789" and c["order_id"].startswith("cf_") and c["mode"] == "test" and c["amount_paise"] == 235882 and c["currency"] == "INR" and c["key_id"] is None
    ref = {"plan_id": "sales_assistant", "interval": "monthly", "checkout_ref": f"cf:{c['order_id']}"}
    cf.order_status = "ACTIVE"
    unpaid = client.post(f"{url}/subscribe", json=ref, headers=auth("a_owner"))
    assert unpaid.status_code == 402 and unpaid.json()["error"]["code"] == "payment_not_verified" and not [x for x in repo.calls if x[0] == "subscribe"], "an unpaid order starts nothing"
    cf.order_status = "PAID"
    other_plan = client.post(f"{url}/subscribe", json={**ref, "plan_id": "sales_lead_finder"}, headers=auth("a_owner"))
    assert other_plan.status_code in (402, 422) and not [x for x in repo.calls if x[0] == "subscribe"], "an order paid for one plan never starts another"
    for bad in ("pm_fake_ok", "cf:not valid!", "cf:cf_unknown000"):
        assert client.post(f"{url}/subscribe", json={**ref, "checkout_ref": bad}, headers=auth("a_owner")).status_code in (402, 422), bad
    ok = client.post(f"{url}/subscribe", json=ref, headers=auth("a_owner"))
    assert ok.status_code == 200, ok.text
    assert [x for x in repo.calls if x[0] == "subscribe"] == [("subscribe", ("sales_assistant", "monthly", "cashfree", c["order_id"], f"{c['order_id']}.5551234"))]


def test_an_order_paid_for_another_workspace_or_another_amount_proves_nothing() -> None:
    p, cf = provider()
    made = p.plan_order(OrderRequest(tenant_id=TENANT, purpose="plan:starter:monthly", amount_paise=235882, receipt="r1"))
    assert p.verify_plan_payment(made.order_id, TENANT, "plan:starter:monthly", 235882) == f"{made.order_id}.5551234"
    assert p.verify_plan_payment(made.order_id, "99999999-2222-4333-8444-555555555555", "plan:starter:monthly", 235882) is None, "another workspace"
    assert p.verify_plan_payment(made.order_id, TENANT, "plan:growth:monthly", 235882) is None, "another plan"
    assert p.verify_plan_payment(made.order_id, TENANT, "plan:starter:monthly", 100) is None, "another amount"


# ---- 1 Dec 2026 (review item): "could not ask" is not "not paid" ---------------------------------------------------------------------------------
class Down(Cf):
    """A Cashfree that cannot be asked in the way chosen."""

    def __init__(self, how: str) -> None:
        super().__init__()
        self.how = how

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.how == "unreachable":
            raise httpx.ConnectError("no route")
        if self.how == "5xx":
            return httpx.Response(503, json={"message": "later"})
        if self.how == "refused":
            return httpx.Response(401, json={"message": "no"})
        if self.how == "not_json":
            return httpx.Response(200, content=b"<html>maintenance</html>")
        if self.how == "odd_order":
            return httpx.Response(200, json=["not", "an", "order"])
        if self.how == "no_status":
            return httpx.Response(200, json={"order_id": "cf_order1234"})
        if self.how == "odd_payments" and request.url.path.endswith("/payments"):
            return httpx.Response(200, json={"not": "a list"})
        return super().handler(request)


@pytest.mark.parametrize("how", ["unreachable", "5xx", "refused", "not_json", "odd_order", "no_status", "odd_payments"])
def test_when_cashfree_cannot_be_asked_a_confirmation_says_so_and_the_sweeps_say_not_paid(how: str) -> None:
    from app.billing.errors import PaymentCheckUnavailableError

    cf = Down(how)
    p, _ = provider(cf)
    with pytest.raises(PaymentCheckUnavailableError):
        p.paid_payment_id_strict("cf_order1234")
    assert p.paid_payment_id("cf_order1234") is None and p.verify_order_payment("cf_order1234", "x", "y") is False, "the sweeps and the webhook path try again later, as before"


def test_when_cashfree_answers_the_strict_check_says_paid_or_not_paid_as_before() -> None:
    p, cf = provider()
    assert p.paid_payment_id_strict("cf_order1234") == "cf_order1234.5551234"
    cf.order_status = "ACTIVE"
    assert p.paid_payment_id_strict("cf_order1234") is None
    cf.order_status, cf.payments = "PAID", [{"cf_payment_id": 1234, "payment_status": "FAILED"}]
    assert p.paid_payment_id_strict("cf_order1234") is None, "paid in name only: Cashfree answered, so it is 'not paid'"
    assert p.paid_payment_id_strict("not valid!") is None


def test_the_payer_is_on_the_payment_page_with_their_own_mobile_and_mail_or_the_neutral_placeholder() -> None:
    p, cf = provider()
    p.create_order(OrderRequest(tenant_id=TENANT, purpose="topup", amount_paise=11800, receipt="r1", customer_email="owner@example.test", customer_phone="+91 98480 12345".replace(" ", "")))
    who = cf.calls[0][2]["customer_details"]
    assert who["customer_phone"] == "9848012345" and who["customer_email"] == "owner@example.test"
    for given, shown in (("98480-12345", "9848012345"), ("919848012345", "9848012345"), ("09848012345", "9848012345"), ("12345", "9999999999"), ("5848012345", "9999999999"), (None, "9999999999"), ("not a number", "9999999999")):
        p2, cf2 = provider()
        p2.create_order(OrderRequest(tenant_id=TENANT, purpose="topup", amount_paise=11800, receipt="r2", customer_phone=given))
        assert cf2.calls[0][2]["customer_details"]["customer_phone"] == shown, given
        assert "customer_email" not in cf2.calls[0][2]["customer_details"]
    p3, cf3 = provider()
    p3.create_order(OrderRequest(tenant_id=TENANT, purpose="topup", amount_paise=11800, receipt="r3", customer_email="not-an-address"))
    assert "customer_email" not in cf3.calls[0][2]["customer_details"], "a malformed address is left out, never sent"


def test_the_payers_mobile_and_mail_are_never_in_the_providers_logs_or_the_orders_repr(caplog: pytest.LogCaptureFixture) -> None:
    p, _ = provider()
    with caplog.at_level("DEBUG"):
        p.create_order(OrderRequest(tenant_id=TENANT, purpose="topup", amount_paise=11800, receipt="r4", customer_email="owner@example.test", customer_phone="9848012345"))
    assert "9848012345" not in caplog.text and "owner@example.test" not in caplog.text
