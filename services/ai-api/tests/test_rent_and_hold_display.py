"""Audit 22 Dec, items 12 + 13 (display only): the number's next rent next to the balance, and whether the balance covers the first month that Start holds. Nothing is charged, held or changed."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from app.pricing.rent_outlook import rent_outlook
from tests.fakes import TENANT_A, auth, make_client
from tests.test_business_kyc import T as KYC
from tests.test_business_kyc import world as kyc_world

NUMBER = {"number": "+919800000001", "monthly_price_paise": 49900, "paid_until": "2027-01-18T04:00:00+00:00", "renews": True}


def test_the_next_rent_and_what_the_balance_lacks() -> None:
    assert rent_outlook([NUMBER], 8850, exempt=False) == {"next_rent_paise": 49900, "next_rent_due_on": "2027-01-18", "rent_shortfall_paise": 41050, "rent_overdue": False}
    assert rent_outlook([NUMBER], 60000, exempt=False)["rent_shortfall_paise"] == 0
    two = [NUMBER, {**NUMBER, "number": "+919800000002", "paid_until": "2027-01-18T10:00:00+00:00"}, {**NUMBER, "number": "+919800000003", "paid_until": "2027-02-01T10:00:00+00:00"}]
    assert rent_outlook(two, 0, exempt=False) == {"next_rent_paise": 99800, "next_rent_due_on": "2027-01-18", "rent_shortfall_paise": 99800, "rent_overdue": False}
    late_utc = {**NUMBER, "paid_until": "2027-01-17T20:00:00+00:00"}   # 01:30 on 18 January in India
    assert rent_outlook([late_utc], 0, exempt=False)["next_rent_due_on"] == "2027-01-18"


def test_a_debt_is_added_because_a_top_up_pays_it_first() -> None:
    """Review of #1713 (23 Dec): pricing.credit pays an open debt FIRST, so with Rs 50 owed and Rs 0 left the owner must add rent + owed: 49,900 + 5,000 = 54,900 paise."""
    from datetime import date

    out = rent_outlook([NUMBER], 0, exempt=False, owed_paise=5000, today=date(2026, 12, 23))
    assert out["rent_shortfall_paise"] == 54900 and out["rent_overdue"] is False
    assert rent_outlook([NUMBER], 60000, exempt=False, owed_paise=5000)["rent_shortfall_paise"] == 0, "a balance that covers both: nothing to add"
    assert rent_outlook([NUMBER], 0, exempt=False, owed_paise=-1)["rent_shortfall_paise"] == 49900, "a negative owed is never subtracted"


def test_a_rent_whose_day_has_passed_is_overdue() -> None:
    from datetime import date

    late = {**NUMBER, "paid_until": "2026-12-18T04:00:00+00:00"}
    out = rent_outlook([late], 0, exempt=False, today=date(2026, 12, 23))
    assert out["next_rent_due_on"] == "2026-12-18" and out["rent_overdue"] is True
    assert rent_outlook([late], 0, exempt=False, today=date(2026, 12, 18))["rent_overdue"] is False, "the due day itself is not overdue yet"


def test_nothing_is_said_when_no_rent_will_be_taken() -> None:
    empty = {"next_rent_paise": None, "next_rent_due_on": None, "rent_shortfall_paise": 0, "rent_overdue": False}
    assert rent_outlook([NUMBER], 0, exempt=True) == empty, "a billing-exempt workspace is never charged rent"
    assert rent_outlook([{**NUMBER, "paid_until": None}], 0, exempt=False) == empty, "the monthly rent is not on yet"
    assert rent_outlook([{**NUMBER, "renews": False}], 0, exempt=False) == empty, "Stack19 stopped renewing it"
    assert rent_outlook([{**NUMBER, "monthly_price_paise": None}], 0, exempt=False) == empty
    assert rent_outlook([NUMBER], None, exempt=False)["rent_shortfall_paise"] == 0


class Pricing:
    def __init__(self, paise: int, fails: bool = False, owed: int = 0) -> None:
        self.paise, self.fails, self.owed = paise, fails, owed

    def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> Any:
        if self.fails:
            raise RuntimeError("down")
        from app.pricing.service import balance_out
        return balance_out({"owed_paise": self.owed, "balance_paise": self.paise, "plan_id": "pay_per_use", "plan_name": "Pay as you go", "topup_available": True, "free_start_granted": True, "free_start_left_paise": 0, "included_minutes": 0, "included_minutes_left": 0}, exempt=exempt)


class Listing:
    def numbers(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return [{**NUMBER, "id": None, "display": "+91 98000 00001", "type": "mobile", "state": "calls_on", "ready_hint": None, "label": None, "takes_real_calls": False, "takes_real_calls_reason": "not_live"}]

    def rent_rows(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return [{"monthly_price_paise": NUMBER["monthly_price_paise"], "paid_until": NUMBER["paid_until"], "renews": True}]

    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"mobile": False}


def dpdp(exempt: bool) -> Any:
    return SimpleNamespace(repository=SimpleNamespace(lapse_status=lambda token, tenant_id: {"exempt": exempt}))


def test_the_numbers_page_and_the_balance_carry_the_next_rent() -> None:
    client, _ = make_client(pricing=Pricing(8850), number_listing=Listing(), dpdp=dpdp(False))
    page = client.get(f"/v1/tenants/{TENANT_A.id}/numbers", headers=auth("a_owner")).json()
    assert (page["next_rent_paise"], page["next_rent_due_on"], page["rent_shortfall_paise"]) == (49900, "2027-01-18", 41050)
    body = client.get(f"/v1/tenants/{TENANT_A.id}/billing/balance", headers=auth("a_owner")).json()
    assert (body["next_rent_paise"], body["next_rent_due_on"], body["rent_shortfall_paise"]) == (49900, "2027-01-18", 41050) and body["balance_paise"] == 8850
    exempt, _ = make_client(pricing=Pricing(0), number_listing=Listing(), dpdp=dpdp(True))
    page = exempt.get(f"/v1/tenants/{TENANT_A.id}/numbers", headers=auth("a_owner")).json()
    assert page["next_rent_paise"] is None and page["rent_shortfall_paise"] == 0
    down, _ = make_client(pricing=Pricing(0, fails=True), number_listing=Listing())
    page = down.get(f"/v1/tenants/{TENANT_A.id}/numbers", headers=auth("a_owner"))
    assert page.status_code == 200 and page.json()["next_rent_paise"] is None and len(page.json()["numbers"]) == 1


def test_the_balance_reads_the_rent_without_the_verification_or_voicelink() -> None:
    """Every page frame reads the balance: the next rent comes from ONE database read of the numbers, never the KYC check (which may ask VoiceLink, 15 s)."""
    from app.numbers.service import NumberListing

    class Repo:
        def __init__(self) -> None:
            self.reads = 0

        def listing(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
            self.reads += 1
            return [{"id": str(uuid.uuid4()), "number": NUMBER["number"], "kind": "mobile", "state": "calls_on", "monthly_price_paise": 49900, "paid_until": NUMBER["paid_until"], "renews": True}]

    class NoKyc:
        def __getattr__(self, name: str) -> Any:
            raise AssertionError(f"the balance asked the verification: {name}")

    repo = Repo()
    client, _ = make_client(pricing=Pricing(8850), number_listing=NumberListing(repo, NoKyc(), live=True), dpdp=dpdp(False))  # type: ignore[arg-type]
    body = client.get(f"/v1/tenants/{TENANT_A.id}/billing/balance", headers=auth("a_viewer")).json()
    assert (body["next_rent_paise"], body["rent_shortfall_paise"]) == (49900, 41050) and repo.reads == 1


def test_the_verification_status_says_what_start_holds_and_whether_the_balance_covers_it() -> None:
    import httpx

    from app.business_kyc.service import BusinessKycService
    from app.telephony.voicelink_api import VoicelinkApi
    from tests.test_business_kyc import FakeVoiceLink, Repo

    def kyc(pricing: Any, exempt: bool) -> tuple[Any, Repo]:
        repo, vl = Repo(), FakeVoiceLink()
        api = VoicelinkApi("u", "p", base_url="https://vl.test/api/v1", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(vl.handler)))
        client, _ = make_client(business_kyc=BusinessKycService(repo, api, return_url="https://stack19.test/kyc/done"), pricing=pricing, dpdp=dpdp(exempt))
        return client, repo

    short, repo = kyc(Pricing(0), False)
    out = short.get(KYC, headers=auth("a_owner")).json()
    assert out["hold_paise"] == 49900 and out["can_afford"] is False and repo.reserve is None, "only read: nothing is held"
    debt, _ = kyc(Pricing(0, owed=5000), False)
    assert debt.get(KYC, headers=auth("a_owner")).json()["can_afford"] is False, "with a debt the balance is 0 (a debt only exists once the credits ran out), so Start's hold does not fit"
    rich, _ = kyc(Pricing(60000), False)
    assert rich.get(KYC, headers=auth("a_owner")).json()["can_afford"] is True
    free, _ = kyc(Pricing(0), True)
    out = free.get(KYC, headers=auth("a_owner")).json()
    assert out["hold_paise"] == 0 and out["can_afford"] is True, "an exempt workspace is never held anything"
    unknown, _ = kyc(Pricing(0, fails=True), False)
    out = unknown.get(KYC, headers=auth("a_owner")).json()
    assert out["hold_paise"] == 49900 and out["can_afford"] is True, "an unreadable balance never blocks: Start answers 402 with the amount if short"
    held, repo = kyc(Pricing(0), False)
    repo.reserve = {"state": "held", "amount": 49900}
    out = held.get(KYC, headers=auth("a_owner")).json()
    assert out["hold_paise"] == 0 and out["can_afford"] is True and out["reserve"]["state"] == "held", "Start already took the first month: nothing more is held"
    repo.reserve = {"state": "applied", "amount": 49900}
    assert held.get(KYC, headers=auth("a_owner")).json()["hold_paise"] == 0
    repo.reserve = {"state": "refunded", "amount": 0}
    assert held.get(KYC, headers=auth("a_owner")).json()["hold_paise"] == 49900, "refunded: a new Start holds again"
    client, *_ = kyc_world()
    assert client.get(KYC, headers=auth("a_owner")).json()["hold_paise"] == 49900
