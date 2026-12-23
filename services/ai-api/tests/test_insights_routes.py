"""The performance summary and usage by AI employee routes (docs/contracts/insights.md). The database (pgTAP 282) proves every number; here the roles, the days, the shapes, the texts and the nulls."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from tests.fakes import TENANT_A, auth, make_client

BASE = f"/v1/tenants/{TENANT_A.id}"
EID = "11111111-1111-4111-8111-111111111111"


class FakeInsights:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, bool | None]] = []
        self.empty = False

    def performance(self, token: str, tenant_id: uuid.UUID, days: int, include_test: bool) -> dict[str, Any]:
        self.calls.append(("performance", days, include_test))
        if self.empty:
            return {"days": days, "include_test": include_test, "attempt_limit": 3, "calls": {"total": 0, "answered": 0, "qualified": 0, "callbacks": 0, "answer_rate": None, "qualified_rate": None},
                    "never_reached": 0, "speed_to_first_call_median_s": None, "avg_attempts_to_reach": None, "funnel": {"received": 0, "dialed": 0, "answered": 0, "qualified": 0, "visit_booked": 0}, "by_day": []}
        return {"days": days, "include_test": include_test, "attempt_limit": 3, "calls": {"total": 7, "answered": 3, "qualified": 2, "callbacks": 1, "answer_rate": 0.5, "qualified_rate": 0.6667},
                "never_reached": 1, "speed_to_first_call_median_s": 100, "avg_attempts_to_reach": 1.0, "funnel": {"received": 4, "dialed": 3, "answered": 2, "qualified": 1, "visit_booked": 1},
                "by_day": [{"day": "2026-11-27", "calls": 3, "answered": 2, "qualified": 1}],
                "by_hour": [{"hour": h, "calls": 2 if h == 10 else 0, "answered": 1 if h == 10 else 0} for h in range(24)]}

    def usage_by_employee(self, token: str, tenant_id: uuid.UUID, days: int) -> dict[str, Any]:
        self.calls.append(("usage", days, None))
        if self.empty:
            return {"days": days, "total_spent_paise": 0, "employees": [{"employee_id": EID, "name": "Priya", "role": "sales", "is_default": True, "status": "on", "spent_paise": 0, "calls": 0, "minutes": 0.0, "avg_paise_per_call": None, "avg_call_seconds": None, "share": None}],
                    "searches": {"spent_paise": 0, "searches": 0, "share": None}, "balance_paise": 5000, "spent_14d_paise": 0, "daily_spend_paise": None, "runway_days": None, "spent_24h_paise": 0, "calls_30d": 0, "last_top_up": None}
        return {"days": days, "total_spent_paise": 600, "employees": [{"employee_id": EID, "name": "Priya", "role": "sales", "is_default": True, "status": "on", "spent_paise": 550, "calls": 3, "minutes": 4.0, "avg_paise_per_call": 183, "avg_call_seconds": 80, "share": 0.9167}],
                "searches": {"spent_paise": 50, "searches": 1, "share": 0.0833}, "balance_paise": 99400, "spent_14d_paise": 600, "daily_spend_paise": 43, "runway_days": 2319, "spent_24h_paise": 300, "calls_30d": 3,
                "last_top_up": {"at": "2026-11-27T10:58:16+00:00", "amount_paise": 100000}}


def test_performance_is_for_owner_admin_and_sales_and_the_days_are_7_30_or_90() -> None:
    fake = FakeInsights()
    client, _ = make_client(insights=fake)
    for user in ("a_owner", "a_admin", "a_sales"):
        assert client.get(f"{BASE}/performance", headers=auth(user)).status_code == 200, user
    assert client.get(f"{BASE}/performance", headers=auth("a_viewer")).status_code == 403
    assert client.get(f"{BASE}/performance", headers=auth("outsider")).status_code == 404
    assert client.get(f"{BASE}/performance").status_code == 401
    assert client.get(f"{BASE}/performance", params={"days": 90, "include_test": "true"}, headers=auth("a_owner")).status_code == 200
    assert fake.calls[0] == ("performance", 30, False) and fake.calls[-1] == ("performance", 90, True)
    for bad in (0, 14, 365, "x"):
        assert client.get(f"{BASE}/performance", params={"days": bad}, headers=auth("a_owner")).status_code == 422, bad


def test_performance_has_the_closed_shape_and_honest_nulls_when_there_is_no_data() -> None:
    fake = FakeInsights()
    client, _ = make_client(insights=fake)
    full = client.get(f"{BASE}/performance", headers=auth("a_owner")).json()
    assert full["calls"]["qualified_rate"] == 0.6667 and full["funnel"] == {"received": 4, "dialed": 3, "answered": 2, "qualified": 1, "visit_booked": 1} and full["by_day"][0]["day"] == "2026-11-27"
    fake.empty = True
    empty = client.get(f"{BASE}/performance", headers=auth("a_owner")).json()
    assert empty["calls"]["qualified_rate"] is None and empty["calls"]["answer_rate"] is None and empty["speed_to_first_call_median_s"] is None and empty["avg_attempts_to_reach"] is None
    assert empty["calls"]["total"] == 0 and empty["never_reached"] == 0 and empty["by_day"] == []


def test_performance_carries_the_busiest_hours_as_an_additive_field() -> None:
    fake = FakeInsights()
    client, _ = make_client(insights=fake)
    got = client.get(f"{BASE}/performance", headers=auth("a_owner")).json()
    assert [h["hour"] for h in got["by_hour"]] == list(range(24)), "24 rows, India time, zeros included"
    assert got["by_hour"][10] == {"hour": 10, "calls": 2, "answered": 1} and got["by_hour"][3] == {"hour": 3, "calls": 0, "answered": 0}
    assert sum(h["calls"] for h in got["by_hour"]) == 2
    assert set(got) >= {"calls", "funnel", "by_day", "by_hour"}, "the old keys are all still there"
    fake.empty = True   # an older database that does not know the field yet: the answer is still valid, the list is empty
    old = client.get(f"{BASE}/performance", headers=auth("a_owner")).json()
    assert old["by_hour"] == [] and old["by_day"] == []


def test_usage_by_employee_is_for_owner_and_admin_only_with_texts_a_runway_and_totals() -> None:
    client, _ = make_client(insights=FakeInsights())
    for user in ("a_owner", "a_admin"):
        assert client.get(f"{BASE}/billing/usage-by-employee", headers=auth(user)).status_code == 200, user
    for user, code in (("a_sales", 403), ("a_viewer", 403), ("outsider", 404)):
        assert client.get(f"{BASE}/billing/usage-by-employee", headers=auth(user)).status_code == code, user
    got = client.get(f"{BASE}/billing/usage-by-employee", params={"days": 7}, headers=auth("a_owner")).json()
    e = got["employees"][0]
    assert got["days"] == 7 and got["total_spent_text"] == "₹6" and (e["spent_text"], e["avg_per_call_text"], e["avg_call_seconds"], e["share"]) == ("₹5.50", "₹1.83", 80, 0.9167)
    # audit 22 Dec (item 11): the pace is the last 7 days' calls and searches (₹5.50 + ₹0.50 = ₹6 / 7 days); ₹994 lasts 1159 days at it
    assert got["daily_spend_paise"] == 86 and got["rent"] is None
    assert got["runway_days"] == 1159 and got["runway_text"] == "about 1159 days" and got["balance_text"] == "₹994" and got["spent_24h_text"] == "₹3" and got["calls_30d"] == 3
    assert got["last_top_up"] == {"at": "2026-11-27T10:58:16Z", "amount_paise": 100000, "amount_text": "₹1,000"} and got["searches"]["spent_text"] == "₹0.50"
    assert client.get(f"{BASE}/billing/usage-by-employee", params={"days": 5}, headers=auth("a_owner")).status_code == 422


def test_no_spend_means_no_runway_not_a_made_up_one() -> None:
    fake = FakeInsights()
    fake.empty = True
    client, _ = make_client(insights=fake)
    got = client.get(f"{BASE}/billing/usage-by-employee", headers=auth("a_owner")).json()
    assert got["runway_days"] is None and got["runway_text"] is None and got["daily_spend_paise"] is None and got["last_top_up"] is None
    assert got["employees"][0]["avg_paise_per_call"] is None and got["employees"][0]["avg_per_call_text"] is None and got["employees"][0]["share"] is None


def test_without_the_reader_it_is_a_plain_503() -> None:
    client, _ = make_client()
    assert client.get(f"{BASE}/performance", headers=auth("a_owner")).status_code == 503



def test_the_rent_gets_its_own_row_and_is_not_daily_spending() -> None:
    """Audit 22 Dec, items 10 + 11: Practice had ₹12.50 of calls and ₹499 of rent in a ₹511.50 total with no rent row, and "about 2 days" left with ₹88.50."""
    from app.insights.routes import pace, rent_row

    d = {"days": 30, "total_spent_paise": 51150, "employees": [{"spent_paise": 1250}], "searches": {"spent_paise": 0}, "balance_paise": 8850}
    assert rent_row(d) == {"label": "Phone number and other charges", "spent_paise": 49900, "spent_text": "₹499", "share": 0.9756}
    assert pace({**d, "days": 7, "total_spent_paise": 50250, "employees": [{"spent_paise": 350}]}, 8850) == (50, 177), "₹3.50 of calls in 7 days: 50 paise a day, 177 days; the ₹499 rent is not in the pace"
    assert pace({"employees": [], "searches": {"spent_paise": 0}}, 8850) == (None, None)
    assert rent_row({"total_spent_paise": 600, "employees": [{"spent_paise": 550}], "searches": {"spent_paise": 50}}) is None
