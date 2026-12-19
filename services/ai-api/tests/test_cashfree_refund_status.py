"""The refund with Cashfree-shaped answers (16 Dec 2026): SUCCESS makes the credit note, PENDING / ONHOLD leave the balance out with no credit note until the status is SUCCESS, FAILED / CANCELLED give the balance back, a
409 (or a 400) is read back by our own refund id before anything is decided, and an unclear answer is `unconfirmed` (the balance stays out). Fakes only: no network."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from typing import Any, cast

import httpx
import pytest

from app.billing.cashfree import CashfreeBilling, _refund_id
from app.credits.models import RefundIn
from app.credits.service import CreditsService, RefundDeclinedError, RefundUnconfirmedError
from tests.fakes import TENANT_A, auth
from tests.test_cashfree_billing import NOW, TEST_KEY, WEBHOOK
from tests.test_credits_topup import FY, Ledger, world

ORDER = "cf_order1234"
PAY = f"{ORDER}.5551234"
KEY = "refund-key-0001"
BODY = RefundIn(reason_code="customer_asked", reason_text="practice top-up", idempotency_key=KEY)


class Cf:
    """Cashfree's refund endpoints: what POST answers, what GET answers (by our refund id)."""

    def __init__(self, post: tuple[int, dict[str, Any]] | Exception = (200, {"cf_refund_id": 7771, "refund_status": "SUCCESS"}), get: tuple[int, dict[str, Any]] = (404, {})) -> None:
        self.post, self.get = post, get
        self.calls: list[tuple[str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        if request.method == "POST" and request.url.path.endswith("/refunds"):
            if isinstance(self.post, Exception):
                raise self.post
            return httpx.Response(self.post[0], json=self.post[1])
        if request.method == "GET" and "/refunds/" in request.url.path:
            return httpx.Response(self.get[0], json=self.get[1])
        return httpx.Response(404, json={})

    @property
    def posts(self) -> int:
        return sum(1 for m, _ in self.calls if m == "POST")


def provider(cf: Cf) -> CashfreeBilling:
    return CashfreeBilling("TEST123", TEST_KEY, WEBHOOK, client=httpx.Client(transport=httpx.MockTransport(cf.handler)), clock=lambda: NOW)


def service(cf: Cf) -> tuple[CreditsService, Ledger]:
    ledger = Ledger()
    ledger.orders["order_x"] = {"tenant": TENANT_A.id, "base": 100000, "total": 118000, "status": "paid", "payment": PAY, "failure": None, "invoice": f"S19-{FY}-000001"}
    ledger.invoices.append(f"S19-{FY}-000001")
    ledger.b["balance_paise"] = 100000
    return CreditsService(ledger, SimpleNamespace(provider=provider(cf))), ledger  # type: ignore[arg-type]


def refund(svc: CreditsService, key: str = KEY) -> Any:
    return svc.refund("tok", TENANT_A.id, "order_x", RefundIn(reason_code="customer_asked", reason_text="practice top-up", idempotency_key=key))


def test_success_is_done_with_the_credit_note() -> None:
    cf = Cf()
    svc, ledger = service(cf)
    out = refund(svc)
    assert out.status == "done" and out.credit_note_number == "C19-2627-000001" and out.refund_paise == 118000 and ledger.refund_calls == ["finish:True"] and ledger.b["balance_paise"] == 0


@pytest.mark.parametrize("word", ["PENDING", "ONHOLD", "PENDING_APPROVAL"])
def test_pending_onhold_and_pending_approval_leave_the_balance_out_and_make_no_credit_note(word: str) -> None:
    cf = Cf(post=(200, {"cf_refund_id": 7771, "refund_status": word}))
    svc, ledger = service(cf)
    out = refund(svc)
    assert out.status == "pending" and out.credit_note_number is None and out.replayed is False
    assert ledger.refund_calls == [] and ledger.b["balance_paise"] == 0, "no credit note, and the balance stays out while money may go"
    assert ledger.refunds[KEY].get("provider_ref") == "7771", "the provider's refund id is kept on the pending refund"


@pytest.mark.parametrize("word", ["FAILED", "CANCELLED", "REJECTED"])
def test_failed_cancelled_and_rejected_are_declined_and_give_the_balance_back(word: str) -> None:
    svc, ledger = service(Cf(post=(200, {"cf_refund_id": 7771, "refund_status": word})))
    with pytest.raises(RefundDeclinedError):
        refund(svc)
    assert ledger.refund_calls == ["finish:False"] and ledger.b["balance_paise"] == 100000


def test_a_409_is_read_back_and_settled_by_what_cashfree_says() -> None:
    for word, expect in (("SUCCESS", "done"), ("PENDING", "pending")):
        cf = Cf(post=(409, {"code": "refund_already_exists"}), get=(200, {"cf_refund_id": 7771, "refund_status": word}))
        svc, ledger = service(cf)
        assert refund(svc).status == expect, word
        assert cf.posts == 1 and ("GET", f"/pg/orders/{ORDER}/refunds/{_refund_id(KEY)}") in cf.calls, "asked once, then read by our own refund id"
    cf = Cf(post=(409, {}), get=(200, {"cf_refund_id": 7771, "refund_status": "FAILED"}))
    svc, ledger = service(cf)
    with pytest.raises(RefundDeclinedError):
        refund(svc)
    assert ledger.b["balance_paise"] == 100000


def test_a_409_that_cannot_be_read_back_is_unconfirmed_and_the_balance_stays_out() -> None:
    gets: list[tuple[int, dict[str, Any]]] = [(404, {}), (500, {})]
    for get in gets:
        svc, ledger = service(Cf(post=(409, {}), get=get))
        with pytest.raises(RefundUnconfirmedError):
            refund(svc)
        assert ledger.refund_calls == [] and ledger.b["balance_paise"] == 0, get


def test_a_400_for_a_refund_cashfree_does_not_know_is_declined_but_one_it_knows_is_settled() -> None:
    svc, ledger = service(Cf(post=(400, {"message": "bad amount"}), get=(404, {})))
    with pytest.raises(RefundDeclinedError):
        refund(svc)
    assert ledger.b["balance_paise"] == 100000
    svc, ledger = service(Cf(post=(400, {}), get=(200, {"cf_refund_id": 7771, "refund_status": "SUCCESS"})))
    assert refund(svc).status == "done"


def test_a_timeout_a_server_error_and_a_2xx_nobody_can_read_are_unconfirmed() -> None:
    for post in (httpx.ConnectTimeout("slow"), (502, {}), (200, {"nothing": True})):
        svc, ledger = service(Cf(post=post))
        with pytest.raises(RefundUnconfirmedError):
            refund(svc)
        assert ledger.refund_calls == [] and ledger.b["balance_paise"] == 0, post


def test_a_retry_of_a_pending_refund_asks_cashfree_instead_of_refunding_again() -> None:
    cf = Cf(post=(200, {"cf_refund_id": 7771, "refund_status": "PENDING"}))
    svc, ledger = service(cf)
    assert refund(svc).status == "pending"
    cf.get = (200, {"cf_refund_id": 7771, "refund_status": "PENDING"})
    again = refund(svc)
    assert again.status == "pending" and again.replayed is True and cf.posts == 1, "never a second POST"
    cf.get = (200, {"cf_refund_id": 7771, "refund_status": "SUCCESS"})
    done = refund(svc)
    assert done.status == "done" and done.credit_note_number == "C19-2627-000001" and cf.posts == 1 and ledger.refund_calls == ["finish:True"]
    svc2, _ = service(Cf(post=(200, {"cf_refund_id": 7771, "refund_status": "PENDING"})))
    refund(svc2)
    cast(Any, svc2)._pricing.provider = provider(Cf(get=(404, {})))
    with pytest.raises(RefundUnconfirmedError):
        refund(svc2)


def test_opening_the_list_settles_a_pending_refund_by_cashfrees_status() -> None:
    cf = Cf(post=(200, {"cf_refund_id": 7771, "refund_status": "PENDING"}))
    svc, ledger = service(cf)
    refund(svc)
    row = svc.topups("tok", TENANT_A.id, 20).items[0]
    assert row.refund_status == "pending" and row.refundable_paise == 0 and row.credit_note_number is None, "still pending: nothing changes"
    cf.get = (200, {"cf_refund_id": 7771, "refund_status": "SUCCESS"})
    row = svc.topups("tok", TENANT_A.id, 20).items[0]
    assert row.refund_status == "done" and row.refunded is True and row.credit_note_number == "C19-2627-000001" and ledger.refund_calls == ["finish:True"]
    assert svc.topups("tok", TENANT_A.id, 20).items[0].refund_status == "done" and ledger.refund_calls == ["finish:True"], "settled once"
    svc2, ledger2 = service(Cf(post=(200, {"cf_refund_id": 7771, "refund_status": "PENDING"})))
    refund(svc2)
    cast(Any, svc2)._pricing.provider = provider(Cf(get=(200, {"cf_refund_id": 7771, "refund_status": "CANCELLED"})))
    row = svc2.topups("tok", TENANT_A.id, 20).items[0]
    assert row.refund_status == "failed" and ledger2.b["balance_paise"] == 100000 and row.refundable_paise == 118000, "a refund that failed gives the balance back and can be tried again"


def test_the_list_says_what_a_refund_would_send_back_and_the_route_is_staff_only() -> None:
    cf = Cf()
    client, ledger, _ = world(provider(cf), admin=True)
    ledger.orders["order_x"] = {"tenant": TENANT_A.id, "base": 100000, "total": 118000, "status": "paid", "payment": PAY, "failure": None, "invoice": f"S19-{FY}-000001"}
    ledger.b["balance_paise"] = 70000
    url = f"/v1/admin/businesses/{TENANT_A.id}/topups"
    assert client.get(url).status_code == 401
    r = client.get(url, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    item = r.json()["items"][0]
    assert item["order_id"] == "order_x" and item["state"] == "paid" and item["total_paise"] == 118000 and item["added_paise"] == 100000 and item["unused_paise"] == 70000
    assert item["refundable_paise"] == 82600 and item["refundable_text"] == "₹826" and item["refunded"] is False and item["refund_status"] is None and item["credit_note_number"] is None
    assert "settle" not in item and "payment_ref" not in json.dumps(item) and PAY not in r.text, "no provider id leaves the API"
    assert client.get(url + "?limit=0", headers=auth("a_owner")).status_code == 422
    assert uuid.UUID(str(TENANT_A.id))


@pytest.mark.parametrize("word", ["SOMETHING_NEW", ""])
def test_a_status_word_nobody_knows_is_not_guessed_it_is_unconfirmed_and_the_balance_stays_out(word: str) -> None:
    svc, ledger = service(Cf(post=(200, {"cf_refund_id": 7771, "refund_status": word})))
    with pytest.raises(RefundUnconfirmedError):
        refund(svc)
    assert ledger.refund_calls == [] and ledger.b["balance_paise"] == 0


def test_a_rejected_refund_found_when_the_list_is_opened_gives_the_balance_back() -> None:
    svc, ledger = service(Cf(post=(200, {"cf_refund_id": 7771, "refund_status": "PENDING_APPROVAL"})))
    refund(svc)
    cast(Any, svc)._pricing.provider = provider(Cf(get=(200, {"cf_refund_id": 7771, "refund_status": "REJECTED"})))
    row = svc.topups("tok", TENANT_A.id, 20).items[0]
    assert row.refund_status == "failed" and ledger.b["balance_paise"] == 100000 and row.refundable_paise == 118000


def test_the_refund_id_comes_from_the_whole_key_so_two_long_keys_with_one_start_never_share_it() -> None:
    from app.billing.cashfree import _refund_id

    one, two = "refund-" + "a" * 50 + "-1", "refund-" + "a" * 50 + "-2"
    assert one[:40] == two[:40] and one != two
    assert _refund_id(one) != _refund_id(two) and _refund_id(one) == _refund_id(one)
    for key in (one, two, "k" * 8, "key with spaces and ünïcode"):
        rid = _refund_id(key)
        assert 3 <= len(rid) <= 40 and rid.isalnum(), rid


def test_cashfree_says_whether_it_knows_a_refund() -> None:
    assert provider(Cf(get=(200, {"cf_refund_id": 7771, "refund_status": "PENDING"}))).refund_exists(PAY, KEY) is True
    assert provider(Cf(get=(404, {}))).refund_exists(PAY, KEY) is False
    assert provider(Cf(get=(502, {}))).refund_exists(PAY, KEY) is None
    assert provider(Cf()).refund_exists("not-a-payment-ref", KEY) is None


def test_staff_can_release_a_refund_cashfree_never_saw_but_never_one_it_knows_or_cannot_be_asked() -> None:
    from app.credits.models import ReleaseIn
    from app.credits.service import RefundKnownError, RefundNotPendingError, RefundTooNewError

    RELEASE = ReleaseIn(reason_code="billing_dispute", reason_text="Cashfree has no such refund after two hours")

    cf = Cf(post=(200, {"cf_refund_id": 7771, "refund_status": "PENDING"}))
    svc, ledger = service(cf)
    with pytest.raises(RefundNotPendingError):
        svc.release_refund("tok", TENANT_A.id, "order_x", RELEASE)   # nothing pending yet
    refund(svc)
    cf.get = (200, {"cf_refund_id": 7771, "refund_status": "PENDING"})
    with pytest.raises(RefundKnownError):
        svc.release_refund("tok", TENANT_A.id, "order_x", RELEASE)
    cf.get = (502, {})
    with pytest.raises(RefundUnconfirmedError):
        svc.release_refund("tok", TENANT_A.id, "order_x", RELEASE)
    assert ledger.b["balance_paise"] == 0, "nothing was handed back while Cashfree knows it or cannot be asked"
    ledger.settle_created = "2999-01-01T00:00:00+00:00"   # type: ignore[attr-defined]
    cf.get = (404, {})
    with pytest.raises(RefundTooNewError):
        svc.release_refund("tok", TENANT_A.id, "order_x", RELEASE)
    del ledger.settle_created   # type: ignore[attr-defined]
    out = svc.release_refund("tok", TENANT_A.id, "order_x", RELEASE)
    assert out.released is True and ledger.refund_calls[-1] == "finish:False" and ledger.b["balance_paise"] == 100000, "Cashfree never saw it: the balance is back and the top-up can be refunded again"
    assert ledger.released_with == ("billing_dispute", "Cashfree has no such refund after two hours"), "the staff reason reaches the database's release (its staff-log row)"
