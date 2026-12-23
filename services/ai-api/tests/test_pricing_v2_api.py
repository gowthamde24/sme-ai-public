"""Billing v2 API (the owner's final pricing, 13 Nov 2026): everything shown in rupees, never "credits"; the catalogue, the balance with its words, the free start, the estimate. A fake repository; the rules are pgTAP 193."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any, cast

import pytest

from app.pricing.inr import group, inr, minutes_text
from app.pricing.service import PricingService
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/billing"
CATALOGUE = {
    "gst_percent": 18.0, "free_start_paise": 5000, "lot_days": 90, "extra_number_paise": 29900,
    "plans": [
        {"id": "payg", "name": "Pay as you go", "monthly_paise": 49900, "included_minutes": 0, "rate_paise_per_minute": 500, "numbers_included": 1, "lead_finder": False, "free_searches_month": 2, "extra_search_paise": 4900},
        {"id": "sales_assistant", "name": "Pro", "monthly_paise": 199900, "included_minutes": 500, "rate_paise_per_minute": 500, "numbers_included": 1, "lead_finder": False, "free_searches_month": 10, "extra_search_paise": 3900},
        {"id": "sales_lead_finder", "name": "Business", "monthly_paise": 599900, "included_minutes": 1500, "rate_paise_per_minute": 500, "numbers_included": 1, "lead_finder": False, "free_searches_month": 100, "extra_search_paise": 2900},
    ],
}


class FakeRepo:
    def __init__(self, **balance: Any) -> None:
        self.b: dict[str, Any] = {"balance_paise": 155000, "plan_id": "payg", "plan_name": "Pay as you go", "rate_paise_per_minute": 500, "minutes_estimate": 310, "included_minutes": 0, "included_half_used": 0,
                                  "free_start_granted": True, "free_start_left_paise": 0, "subscription": None, **balance}
        self.granted = False
        self.promo_calls: list[str] = []

    def catalogue(self, token: str) -> dict[str, Any]:
        return CATALOGUE

    def balance(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return dict(self.b)

    def free_start(self, token: str, tenant_id: uuid.UUID, phone_hash: str | None) -> dict[str, Any]:
        first = not self.granted
        self.granted = True
        return {"granted": first, "reason": None if first else "already_granted", "balance_paise": 5000}


def _promo(self: FakeRepo, token: str, tenant_id: uuid.UUID, code: str) -> dict[str, Any]:
    self.promo_calls.append(code)
    answers: dict[str, dict[str, Any]] = {
        "GOOD1": {"redeemed": True, "replayed": False, "credit_paise": 5000, "balance_paise": 160000},
        "AGAIN": {"redeemed": True, "replayed": True, "credit_paise": 5000, "balance_paise": 160000},
        "OLD1": {"redeemed": False, "reason": "expired"},
        "WEIRD": {"redeemed": False, "reason": "a word nobody knows"},
        "SPAM": {"redeemed": False, "reason": "too_many_tries"},
    }
    return answers.get(code, {"redeemed": False, "reason": "unknown_code"})


FakeRepo.promo_redeem = _promo  # type: ignore[attr-defined]


def world(**balance: Any) -> Any:
    client, _ = make_client(pricing=PricingService(cast(Any, FakeRepo(**balance))))
    return client


def test_money_reads_like_a_person_says_it() -> None:
    assert [inr(x) for x in (0, 450, 5000, 155000, 199900, 1999000, 12345600, -250)] == ["₹0", "₹4.50", "₹50", "₹1,550", "₹1,999", "₹19,990", "₹1,23,456", "-₹2.50"]
    assert group(1234567) == "12,34,567" and minutes_text(310) == "about 310 call minutes" and minutes_text(1) == "about 1 call minute"


def test_the_balance_shows_rupees_and_minutes_and_never_the_word_credits() -> None:
    r = world().get(f"{URL}/balance", headers=auth("a_viewer"))
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["balance_text"] == "₹1,550" and b["summary_text"] == "₹1,550 · about 310 call minutes" and b["low"] is False and b["topup_available"] is True
    assert b["plan_id"] == "payg" and b["plan_name"] == "Pay as you go" and b["subscription"] is None and b["free_start_left_text"] is None
    assert "credit" not in r.text.lower()


def test_low_balance_and_the_free_start_left_and_the_included_minutes() -> None:
    low = world(balance_paise=1500, minutes_estimate=3, free_start_left_paise=1500, free_start_granted=True).get(f"{URL}/balance", headers=auth("a_owner")).json()
    assert low["low"] is True and low["free_start_left_text"] == "₹15"
    sub = {"interval": "monthly", "status": "active", "period_end": "2026-12-13T00:00:00+00:00", "cancel_at_period_end": False, "price_locked_until": "2027-11-13T00:00:00+00:00"}
    inc = world(plan_id="sales_assistant", plan_name="Sales Assistant", included_minutes=500, included_half_used=120, subscription=sub).get(f"{URL}/balance", headers=auth("a_owner")).json()
    assert inc["included_minutes_left"] == 440 and inc["subscription"]["interval"] == "monthly"


def test_the_catalogue_is_the_owners_prices_with_their_words() -> None:
    c = world().get("/v1/pricing", headers=auth("a_owner")).json()
    plans = {p["id"]: p for p in c["plans"]}
    assert plans["payg"]["monthly_text"] == "₹499 a month" and plans["payg"]["rate_text"] == "₹5 a minute"
    assert plans["sales_assistant"]["name"] == "Pro" and plans["sales_assistant"]["monthly_text"] == "₹1,999 a month" and plans["sales_assistant"]["rate_text"] == "₹5 a minute" and plans["sales_assistant"]["included_minutes"] == 500
    assert plans["sales_lead_finder"]["name"] == "Business" and plans["sales_lead_finder"]["monthly_text"] == "₹5,999 a month" and plans["sales_lead_finder"]["numbers_included"] == 1 and plans["sales_lead_finder"]["rate_text"] == "₹5 a minute"
    assert plans["sales_lead_finder"]["included_minutes"] == 1500
    # the owner's final table (19-20 Nov 2026): Lead Finder on every plan, 2 / 10 / 100 searches a month, then Rs 49 / 39 / 29; one number on every plan, each extra Rs 299 a month; monthly only
    assert [(p["id"], p["free_searches_month"], p["extra_search_paise"], p["numbers_included"]) for p in c["plans"]] == [("payg", 2, 4900, 1), ("sales_assistant", 10, 3900, 1), ("sales_lead_finder", 100, 2900, 1)]
    assert c["extra_number_paise"] == 29900 and c["extra_number_text"] == "₹299 a month for each extra number"
    assert "Lead Finder: 10 free searches a month, then ₹39 each" in plans["sales_assistant"]["lines"] and "1 business number included, ₹299 a month for each extra one" in plans["payg"]["lines"]
    assert not any(k.startswith("yearly") for p in c["plans"] for k in p), "monthly plans only: no yearly price, no '2 months free'"
    assert c["gst_text"] == "+18% GST on invoices" and c["free_start_text"] == "₹50 free to start, no card"
    text = json.dumps(c).lower()
    assert "credit" not in text and "token" not in text
    assert world().get("/v1/pricing").status_code == 401


class FakeClaim:
    """The sign-up claim (public.signup_trial_claim) as the route sees it: every check lives behind it."""

    def __init__(self, out: dict[str, Any]) -> None:
        self.out = out
        self.calls: list[tuple[uuid.UUID, str | None]] = []

    def claim(self, token: str, tenant_id: uuid.UUID, ip: str | None = None) -> dict[str, Any]:
        self.calls.append((tenant_id, ip))
        return self.out


def world_with_claim(claim: FakeClaim | None, **balance: Any) -> Any:
    client, _ = make_client(pricing=PricingService(cast(Any, FakeRepo(**balance))), signup=claim)
    return client


def test_the_free_start_route_goes_through_the_signup_claim_and_never_grants_on_its_own() -> None:
    """16 Dec 2026 (money): the route used to call the grant as the server account with no phone, giving any Owner the full amount and skipping the e-mail, consent, blocked-domain, once-per-person and cap checks."""
    ok = FakeClaim({"granted": True, "reason": None, "balance_paise": 3000})
    client = world_with_claim(ok)
    assert client.post(f"{URL}/free-start", headers=auth("a_owner")).json() == {"granted": True, "reason": None, "balance_paise": 3000, "balance_text": "₹30"}
    assert len(ok.calls) == 1 and ok.calls[0][1] is None
    assert client.post(f"{URL}/free-start", headers=auth("a_admin")).status_code == 403
    for reason in ("phone_not_verified", "email_unconfirmed", "consent_missing", "daily_cap", "closed", "email_used", "already_granted"):
        refused = FakeClaim({"granted": False, "reason": reason, "balance_paise": None})
        got = world_with_claim(refused, balance_paise=0).post(f"{URL}/free-start", headers=auth("a_owner")).json()
        assert got["granted"] is False and got["reason"] == reason, reason


def test_without_a_signup_claim_the_free_start_route_grants_nothing() -> None:
    """An Owner token cannot get the phone-checked amount without a verified phone: the only way to money here is the claim, which refuses with phone_not_verified; with no claim on the system the route is a 404, never a grant."""
    repo = FakeRepo()
    client, _ = make_client(pricing=PricingService(cast(Any, repo)), signup=None)
    assert client.post(f"{URL}/free-start", headers=auth("a_owner")).status_code == 404
    assert not getattr(repo, "free_started", False)


@pytest.mark.parametrize(("calls", "avg", "cost", "minutes"), [(10, 2.0, 10000, 20.0), (10, 0.3, 2500, 5.0), (4, 1.1, 3000, 6.0)])
def test_the_estimate_rounds_each_call_up_to_a_half_minute_and_uses_the_plan_rate(calls: int, avg: float, cost: int, minutes: float) -> None:
    r = world().post(f"{URL}/estimate", json={"calls": calls, "avg_minutes": avg}, headers=auth("a_owner")).json()
    assert r["cost_paise"] == cost and r["total_minutes"] == minutes and r["rate_text"] == "₹5 a minute" and r["enough"] is True


def test_the_estimate_uses_included_minutes_first_and_says_what_is_short() -> None:
    sub = {"interval": "monthly", "status": "active", "period_end": "2026-12-13T00:00:00+00:00", "cancel_at_period_end": False, "price_locked_until": None}
    inc = world(plan_id="sales_assistant", plan_name="Pro", rate_paise_per_minute=500, included_minutes=500, included_half_used=980, subscription=sub, balance_paise=1000)
    r = inc.post(f"{URL}/estimate", json={"calls": 20, "avg_minutes": 1}, headers=auth("a_owner")).json()
    assert r["included_minutes_used"] == 10.0 and r["paid_minutes"] == 10.0 and r["cost_paise"] == 5000 and r["enough"] is False and r["shortfall_text"] == "₹40 more needed" and r["time_text"] == "about 20 min of calling"
    long = world().post(f"{URL}/estimate", json={"calls": 100, "avg_minutes": 1.5}, headers=auth("a_owner")).json()
    assert long["time_text"] == "about 2 h 30 min of calling"
    assert world().post(f"{URL}/estimate", json={"calls": 0, "avg_minutes": 1}, headers=auth("a_owner")).status_code == 422
    assert world().post(f"{URL}/estimate", json={"calls": 1, "avg_minutes": 1}, headers=auth("a_sales")).status_code == 403


def test_off_it_is_404_as_if_it_did_not_exist() -> None:
    client, _ = make_client()
    assert client.get(f"{URL}/balance", headers=auth("a_owner")).status_code == 404
    assert client.get("/v1/pricing", headers=auth("a_owner")).status_code == 404
    assert client.post(f"{URL}/free-start", headers=auth("a_owner")).status_code == 404


def test_the_balance_says_how_much_is_owed_after_a_call_ran_past_an_empty_wallet() -> None:
    owed = world(balance_paise=0, minutes_estimate=0, owed_paise=750).get(f"{URL}/balance", headers=auth("a_owner")).json()
    assert owed["owed_paise"] == 750 and owed["balance_paise"] == 0
    assert world().get(f"{URL}/balance", headers=auth("a_owner")).json()["owed_paise"] == 0


def test_a_promo_code_is_redeemed_by_the_owner_and_every_answer_is_plain_words() -> None:
    """14 Dec 2026: "Have a code?". The database decides; the API turns its closed answer into rupees and one plain sentence, and never an error for a wrong code."""
    client = world()
    url = f"{URL}/promo"
    ok = client.post(url, json={"code": "GOOD1"}, headers=auth("a_owner"))
    assert ok.status_code == 200 and ok.json() == {"redeemed": True, "replayed": False, "reason": None, "credit_paise": 5000, "credit_text": "₹50", "balance_paise": 160000, "balance_text": "₹1,600", "text": "₹50 of free credit is in your balance."}
    again = client.post(url, json={"code": "AGAIN"}, headers=auth("a_owner")).json()
    assert again["redeemed"] is True and again["replayed"] is True and "already used" in again["text"]
    for code, reason, words in (("OLD1", "expired", "has ended"), ("SPAM", "too_many_tries", "wait an hour"), ("NOPE", "unknown_code", "not right"), ("WEIRD", "unknown_code", "not right")):
        r = client.post(url, json={"code": code}, headers=auth("a_owner"))
        assert r.status_code == 200 and r.json()["redeemed"] is False and r.json()["reason"] == reason and words in r.json()["text"], code
    assert client.post(url, json={"code": "GOOD1"}, headers=auth("a_viewer")).status_code == 403, "only the Owner"
    assert client.post(url, json={"code": ""}, headers=auth("a_owner")).status_code == 422
    assert client.post(url, json={"code": "GOOD1", "extra": 1}, headers=auth("a_owner")).status_code == 422


class _Lapse:
    """public.lapse_erasure_status as GET /billing/access reads it: `exempt` is tenants.billing_exempt."""

    def __init__(self, exempt: bool | None, broken: bool = False) -> None:
        self.exempt, self.broken = exempt, broken

    def lapse_status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if self.broken:
            raise RuntimeError("down")
        return {"erasure_warning_sent_at": None, "demo": False, "exempt": self.exempt}


def world_dpdp(lapse: _Lapse | None, **balance: Any) -> Any:
    from types import SimpleNamespace

    client, _ = make_client(pricing=PricingService(cast(Any, FakeRepo(**balance))), dpdp=SimpleNamespace(repository=lapse) if lapse is not None else None)
    return client


def test_a_billing_exempt_workspace_is_never_low_and_says_it_is_exempt() -> None:
    """Audit 9 (22 Dec 2026): Customer Zero and the demos never top up; the balance's `low` showed a warning with no meaning for them (pricing.is_low already said false). Display only: the amounts are unchanged."""
    empty = {"balance_paise": 0, "minutes_estimate": 0}
    exempt = world_dpdp(_Lapse(True), **empty).get(f"{URL}/balance", headers=auth("a_viewer")).json()
    assert exempt["exempt"] is True and exempt["low"] is False and exempt["balance_paise"] == 0 and exempt["balance_text"] == "₹0"
    for lapse in (_Lapse(False), _Lapse(None), _Lapse(True, broken=True), None):   # not exempt, or unreadable: as before
        got = world_dpdp(lapse, **empty).get(f"{URL}/balance", headers=auth("a_owner")).json()
        assert got["exempt"] is False and got["low"] is True, lapse
    assert world().get(f"{URL}/balance", headers=auth("a_owner")).json()["exempt"] is False
