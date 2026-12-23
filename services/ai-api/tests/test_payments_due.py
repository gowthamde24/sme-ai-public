"""Every payment of the next 31 days on GET /billing/balance (app/pricing/payments_due.py), and a free shop's calls marked as such on GET /billing/usage-by-employee. Display only."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

from app.pricing.payments_due import payments_due
from tests.fakes import TENANT_A, auth, make_client
from tests.test_rent_and_hold_display import Pricing, dpdp

TODAY = date(2026, 12, 23)


def number(until: str | None, price: int | None = 49900, renews: bool = True) -> dict[str, Any]:
    return {"monthly_price_paise": price, "paid_until": until, "renews": renews}


def channel(until: str, **over: Any) -> dict[str, Any]:
    return {"status": "active", "price_paise": 19900, "paid_until": until, "cancel_at_period_end": False, "channel_state": "bought", **over}


def due(numbers: Any, lines: Any, balance: int = 0, **over: Any) -> dict[str, Any]:
    return payments_due(numbers, lines, balance, exempt=over.pop("exempt", False), today=TODAY, **over)


def test_the_next_seven_days_are_added_up_and_the_next_date_after_them_is_said() -> None:
    out = due([number("2026-12-24T05:00:00+00:00"), number("2027-01-10T05:00:00+00:00")], [channel("2026-12-26T05:00:00+00:00"), channel("2027-01-10T05:00:00+00:00")], 50000)
    assert out["complete"] is True and [(i["kind"], i["due_on"], i["amount_paise"]) for i in out["items"]] == [
        ("number", "2026-12-24", 49900), ("channel", "2026-12-26", 19900), ("number", "2027-01-10", 49900), ("channel", "2027-01-10", 19900)]
    assert out["soon"] == {"due_on": "2026-12-24", "last_due_on": "2026-12-26", "amount_paise": 69800, "shortfall_paise": 19800, "overdue": False, "kinds": ["number", "channel"]}, "the balance covers the first payment, not both"
    assert out["later"] == {"due_on": "2027-01-10", "last_due_on": "2027-01-10", "amount_paise": 69800, "shortfall_paise": 89600, "overdue": False, "kinds": ["number", "channel"]}


def test_the_edges_of_the_two_windows() -> None:
    assert due([number("2026-12-30T05:00:00+00:00")], [])["soon"]["due_on"] == "2026-12-30", "7 days from today is still soon"
    out = due([number("2026-12-31T05:00:00+00:00")], [])
    assert out["soon"] is None and out["later"]["due_on"] == "2026-12-31"
    assert len(due([number("2027-01-23T05:00:00+00:00")], [])["items"]) == 1, "31 days"
    assert due([number("2027-01-24T05:00:00+00:00")], []) == {"complete": True, "items": [], "soon": None, "later": None}, "32 days"
    assert due([number("2026-12-30T20:00:00+00:00")], [])["later"]["due_on"] == "2026-12-31", "01:30 in India is the next day"


def test_a_second_month_inside_the_window_is_listed_and_nothing_is_guessed_after_a_late_payment() -> None:
    out = payments_due([number("2027-02-02T05:00:00+00:00")], [], 0, exempt=False, today=date(2027, 2, 1))
    assert [i["due_on"] for i in out["items"]] == ["2027-02-02", "2027-03-02"] and out["later"]["due_on"] == "2027-03-02" and out["later"]["shortfall_paise"] == 99800
    end = payments_due([number("2027-01-31T05:00:00+00:00")], [], 0, exempt=False, today=date(2027, 1, 30))
    assert [i["due_on"] for i in end["items"]] == ["2027-01-31", "2027-02-28"], "the last day of a shorter month, as the database adds a month"
    late = due([number("2026-12-21T05:00:00+00:00"), number("2027-01-22T05:00:00+00:00")], [])
    assert [i["due_on"] for i in late["items"]] == ["2026-12-21", "2027-01-22"] and late["later"] is None, "the late one's next month may come before 22 January"


def test_a_late_payment_and_a_debt_are_part_of_what_is_needed() -> None:
    out = due([number("2026-12-20T05:00:00+00:00")], [channel("2026-12-21T05:00:00+00:00", status="paused")], 0, owed_paise=5000)
    assert out["soon"]["overdue"] is True and out["soon"]["amount_paise"] == 69800 and out["soon"]["shortfall_paise"] == 74800
    assert all(i["overdue"] for i in out["items"])
    assert due([number("2026-12-23T05:00:00+00:00")], [])["soon"]["overdue"] is False, "the day itself is not late"


def test_what_the_renewals_never_take_is_left_out() -> None:
    soon = "2026-12-26T05:00:00+00:00"
    assert due([number(soon, renews=False), number(None), number(soon, None), number(soon, 0)], [])["items"] == []
    assert due([], [channel(soon, cancel_at_period_end=True), channel(soon, channel_state="checking"), channel(soon, channel_state="pending"), channel(soon, status="ended"), channel(soon, price_paise=0)])["items"] == []
    assert due([number(soon)], [channel(soon)], exempt=True) == {"complete": True, "items": [], "soon": None, "later": None}, "a free shop is never charged"


def test_a_read_that_failed_is_said() -> None:
    assert due(None, [])["complete"] is False and due([], None)["complete"] is False
    out = due([number("2026-12-26T05:00:00+00:00")], None)
    assert out["complete"] is False and out["soon"]["amount_paise"] == 49900


class Lines:
    def __init__(self, rows: list[dict[str, Any]] | None) -> None:
        self.rows, self.reads = rows, 0

    def overview(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.reads += 1
        if self.rows is None:
            raise RuntimeError("down")
        return {"enabled": True, "extra": self.rows}


class Numbers:
    def __init__(self, rows: list[dict[str, Any]] | None) -> None:
        self.rows = rows

    def rent_rows(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        if self.rows is None:
            raise RuntimeError("down")
        return self.rows


def _balance(who: str = "a_owner", **runtime: Any) -> dict[str, Any]:
    client, _ = make_client(**{"pricing": Pricing(8850), "dpdp": dpdp(False), **runtime})
    got = client.get(f"/v1/tenants/{TENANT_A.id}/billing/balance", headers=auth(who))
    assert got.status_code == 200
    return got.json()  # type: ignore[no-any-return]


def test_the_balance_carries_every_payment_and_the_old_fields_stay() -> None:
    at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    body = _balance(number_listing=Numbers([number(at)]), extra_lines=Lines([channel(at)]))
    assert (body["next_rent_paise"], body["rent_shortfall_paise"]) == (49900, 41050), "the old fields: the number only"
    assert body["payments_due"]["complete"] is True and body["payments_due"]["soon"]["amount_paise"] == 69800 and body["payments_due"]["soon"]["shortfall_paise"] == 60950


def test_the_balance_says_when_the_payments_could_not_be_read() -> None:
    at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    assert _balance(number_listing=Numbers(None))["payments_due"]["complete"] is False
    body = _balance(number_listing=Numbers([number(at)]), extra_lines=Lines(None))
    assert body["payments_due"]["complete"] is False and body["next_rent_paise"] == 49900
    assert _balance(number_listing=Numbers([number(at)]))["payments_due"]["complete"] is True, "extra channels switched off: none is renewed"
    assert _balance()["payments_due"] is None, "a system without phone numbers"
    lines = Lines(None)
    free = _balance(number_listing=Numbers([number(at)]), extra_lines=lines, dpdp=dpdp(True))
    assert free["payments_due"] == {"complete": True, "items": [], "soon": None, "later": None} and lines.reads == 0


def test_only_owner_and_admin_get_the_payments() -> None:
    at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    for who in ("a_owner", "a_admin"):
        assert _balance(who, number_listing=Numbers([number(at)]), extra_lines=Lines([channel(at)]))["payments_due"]["soon"]["amount_paise"] == 69800
    for who in ("a_sales", "a_viewer"):
        lines = Lines([channel(at)])
        body = _balance(who, number_listing=Numbers([number(at)]), extra_lines=lines)
        assert body["payments_due"] is None and lines.reads == 0 and body["next_rent_paise"] == 49900, "the older fields as before"


def test_an_exempt_flag_that_cannot_be_read_names_no_payment() -> None:
    def down(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        raise RuntimeError("down")

    at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    body = _balance(number_listing=Numbers([number(at)]), extra_lines=Lines([channel(at)]), dpdp=SimpleNamespace(repository=SimpleNamespace(lapse_status=down)))
    assert body["payments_due"] == {"complete": False, "items": [], "soon": None, "later": None} and body["exempt"] is False


def test_a_free_shops_calls_are_marked_and_an_older_database_reads_as_before() -> None:
    row = {"employee_id": str(uuid.uuid4()), "name": "Priya", "role": "sales", "is_default": True, "status": "on", "spent_paise": 0, "calls": 2, "minutes": 3.0, "avg_paise_per_call": None, "avg_call_seconds": 68, "share": None}
    answer = {"days": 30, "total_spent_paise": 0, "employees": [row], "searches": {"spent_paise": 0, "searches": 0, "share": None}, "balance_paise": 0, "spent_24h_paise": 0, "calls_30d": 2, "last_top_up": None}

    class Insights:
        extra: dict[str, Any] = {}

        def usage_by_employee(self, token: str, tenant_id: uuid.UUID, days: int) -> dict[str, Any]:
            return {**answer, "days": days, **self.extra}

    repo = Insights()
    client, _ = make_client(insights=repo)
    url = f"/v1/tenants/{TENANT_A.id}/billing/usage-by-employee"
    assert client.get(url, headers=auth("a_owner")).json()["calls_from"] == "charges", "a database without the key"
    repo.extra = {"calls_from": "calls"}
    body = client.get(url, headers=auth("a_owner")).json()
    assert body["calls_from"] == "calls" and body["employees"][0]["calls"] == 2 and body["employees"][0]["avg_per_call_text"] is None and body["runway_days"] is None
