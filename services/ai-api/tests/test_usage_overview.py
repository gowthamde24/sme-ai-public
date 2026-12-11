"""The Usage overview (docs/contracts/usage-overview.md): what the workspace has used, in one read; a number that does not exist is None with a reason word, never a made-up 0."""

# ruff: noqa: E501

from __future__ import annotations

import dataclasses
from types import SimpleNamespace
from typing import Any

from app.usage_overview import shape
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/usage/overview"


# ---------------------------------------------------------------------------------------------------------- the pure shaping
def test_minutes_and_rupees_are_plain_or_none() -> None:
    assert shape.minutes(90) == 1.5 and shape.minutes(0) == 0.0 and shape.minutes(None) is None and shape.minutes("5") is None and shape.minutes(True) is None and shape.minutes(-3) is None
    assert shape.rupees(12345) == 123.45 and shape.rupees(None) is None and shape.rupees(1.5) is None


def test_the_ai_part_is_unavailable_only_when_both_sources_are_missing() -> None:
    assert shape.ai_section(None, None) == {"today_percent": None, "month_percent": None, "spent_today_rupees": None, "state": None, "reason": "unavailable"}
    one = shape.ai_section({"today_percent": 12, "month_percent": 40, "state": "ok"}, None)
    assert (one["today_percent"], one["month_percent"], one["spent_today_rupees"], one["reason"]) == (12, 40, None, None)


def test_talking_minutes_add_the_ledger_and_the_voice_notes_and_the_month_is_not_made_up() -> None:
    t = shape.talking_section(600, 3600, {"today_seconds": 120, "month_seconds": 6000})
    assert t["today_minutes"] == 12.0 and t["day_limit_minutes"] == 60.0 and t["voice_notes_today_minutes"] == 2.0 and t["voice_notes_month_minutes"] == 100.0
    assert t["month_minutes"] is None and t["reason"] == "not_tracked", "no month is kept for Live talk and dictation: None, not 0"
    assert shape.talking_section(None, None, None)["reason"] == "unavailable"
    only_ledger = shape.talking_section(0, 3600, None)
    assert only_ledger["today_minutes"] == 0.0, "a real zero is a zero"
    assert shape.talking_section(None, None, {"today_seconds": 60, "month_seconds": 60})["today_minutes"] is None, "voice notes alone are not the day's talking time"


def test_the_month_of_talking_is_both_halves_or_none() -> None:
    both = shape.talking_section(600, 3600, {"today_seconds": 0, "month_seconds": 600}, 3000)
    assert both["month_minutes"] == 60.0 and both["reason"] is None, "Live talk and typing (50) plus voice notes (10)"
    assert shape.talking_section(600, 3600, {"today_seconds": 0, "month_seconds": 600}, None)["month_minutes"] is None
    assert shape.talking_section(600, 3600, None, 3000)["month_minutes"] is None, "a month without the voice notes' half would be a made-up total"
    live_only = shape.talking_section(600, 3600, None, 3000)
    assert live_only["live_month_minutes"] == 50.0 and live_only["voice_notes_month_minutes"] is None, "the live-talk month stands on its own when the voice-notes number is missing"
    assert shape.talking_section(600, 3600, {"today_seconds": 0, "month_seconds": 600}, None)["live_month_minutes"] is None
    assert shape.talking_section(600, 3600, {"today_seconds": 0, "month_seconds": 0}, 0)["month_minutes"] == 0.0, "a real zero is a zero"


def test_calls_sum_the_team_and_a_missing_source_is_none() -> None:
    assert shape.calls_section(None) == {"last_30_days_minutes": None, "reason": "unavailable"}
    assert shape.calls_section({"employees": [{"minutes": 10.5}, {"minutes": 4}, {"minutes": None}]}) == {"last_30_days_minutes": 14.5, "reason": None}
    assert shape.calls_section({"employees": []}) == {"last_30_days_minutes": 0.0, "reason": None}


def test_the_team_part_keeps_names_and_turns_paise_into_rupees() -> None:
    t = shape.team_section({"employees": [{"name": "Priya", "role": "receptionist", "calls": 3, "minutes": 7.5, "spent_paise": 1250}]}, 7)
    assert t == {"days": 7, "items": [{"name": "Priya", "role": "receptionist", "calls": 3, "minutes": 7.5, "spent_rupees": 12.5}], "reason": None}
    assert shape.team_section(None, 90) == {"days": 90, "items": None, "reason": "unavailable"}


# ---------------------------------------------------------------------------------------------------------- the route
class Today:
    def ai_usage_percent(self, token: str, tenant: Any) -> dict[str, Any]:
        return {"today_percent": 20, "month_percent": 55, "resets_at_today": "2026-12-06T18:30:00+00:00", "resets_at_month": "2027-01-01T00:00:00+00:00", "state": "ok"}

    def ai_usage(self, token: str, tenant: Any) -> dict[str, Any]:
        return {"cap_micros": 500_000_000, "spent_micros": 123_400_000}


class Insights:
    def __init__(self, boom: bool = False) -> None:
        self.boom = boom
        self.asked: list[int] = []

    def usage_by_employee(self, token: str, tenant: Any, days: int) -> dict[str, Any]:
        self.asked.append(days)
        if self.boom:
            raise RuntimeError("down")
        return {"employees": [{"name": "Priya", "role": "receptionist", "calls": 4, "minutes": 9.0, "spent_paise": 900}]}


class Notes:
    def usage(self, token: str, tenant: Any) -> dict[str, Any]:
        return {"today_seconds": 60, "month_seconds": 600, "day_percent": 1, "month_percent": 2, "state": "ok"}


class Ledger:
    limits = SimpleNamespace(day_seconds=3600)

    def day_limit(self, tenant_id: object) -> int:
        return int(self.limits.day_seconds)

    def __init__(self, store: Any = None) -> None:
        self._store = store if store is not None else object()

    def sync(self, tenant: Any, token: str) -> None:
        return None

    def seconds_left(self, tenant: Any) -> float:
        return 3000.0


class MonthStore:
    def __init__(self, answer: Any) -> None:
        self.answer = answer

    def month(self, token: str, tenant: Any) -> dict[str, Any]:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer  # type: ignore[no-any-return]


def world(*, on: bool = True, insights: Any = None, ledger: bool = True, store: Any = None) -> Any:
    client, _ = make_client()
    rt = client.app.state.runtime  # type: ignore[attr-defined]
    client.app.state.runtime = dataclasses.replace(  # type: ignore[attr-defined]
        rt, usage_overview=on, today=Today(), insights=insights if insights is not None else Insights(), voice_notes=Notes(), browser_voice=SimpleNamespace(ledger=Ledger(store), free_day_seconds=0, free_month_seconds=0) if ledger else None)
    return client


def test_the_overview_puts_the_numbers_that_exist_in_one_answer() -> None:
    insights = Insights()
    r = world(insights=insights).get(URL, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["ai"] == {"today_percent": 20, "month_percent": 55, "spent_today_rupees": 123.4, "state": "ok", "reason": None}
    assert (b["talking"]["today_minutes"], b["talking"]["day_limit_minutes"], b["talking"]["month_minutes"], b["talking"]["reason"]) == (11.0, 60.0, None, "not_tracked")
    assert b["calls"] == {"last_30_days_minutes": 9.0, "reason": None}
    assert b["team"] == {"days": 30, "items": [{"name": "Priya", "role": "receptionist", "calls": 4, "minutes": 9.0, "spent_rupees": 9.0}], "reason": None}
    assert insights.asked == [30], "30 days is read once for both parts"


def test_a_chosen_window_is_read_and_anything_else_is_refused() -> None:
    insights = Insights()
    c = world(insights=insights)
    assert c.get(URL + "?days=7", headers=auth("a_owner")).json()["team"]["days"] == 7 and insights.asked == [30, 7]
    assert c.get(URL + "?days=45", headers=auth("a_owner")).status_code == 422


def test_one_source_down_is_a_null_with_a_reason_and_the_rest_still_comes() -> None:
    r = world(insights=Insights(boom=True), ledger=False).get(URL, headers=auth("a_owner"))
    assert r.status_code == 200
    b = r.json()
    assert b["calls"] == {"last_30_days_minutes": None, "reason": "unavailable"} and b["team"]["items"] is None and b["team"]["reason"] == "unavailable"
    assert b["talking"]["today_minutes"] is None and b["talking"]["reason"] == "unavailable" and b["talking"]["voice_notes_today_minutes"] == 1.0
    assert b["ai"]["month_percent"] == 55


def test_off_is_a_404_and_only_owner_or_admin_may_read_it() -> None:
    assert world(on=False).get(URL, headers=auth("a_owner")).status_code == 404
    c = world()
    assert c.get(URL).status_code == 401
    assert c.get(URL, headers=auth("a_viewer")).status_code == 403 and c.get(URL, headers=auth("a_sales")).status_code == 403
    assert c.get(URL, headers=auth("a_admin")).status_code == 200


def test_the_month_comes_from_the_new_read_and_a_database_without_it_says_not_tracked() -> None:
    with_month = world(store=MonthStore({"month_start": "2026-12-01", "seconds": 3000, "days_counted": 5})).get(URL, headers=auth("a_owner")).json()["talking"]
    assert with_month["month_minutes"] == 60.0 and with_month["reason"] is None and with_month["voice_notes_month_minutes"] == 10.0
    assert with_month["live_month_minutes"] == 50.0
    without = world(store=MonthStore(RuntimeError("function does not exist"))).get(URL, headers=auth("a_owner")).json()["talking"]
    assert without["month_minutes"] is None and without["reason"] == "not_tracked" and without["today_minutes"] == 11.0
