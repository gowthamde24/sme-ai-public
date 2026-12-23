"""A call tells the caller the SHOP's own opening hours (migration 20261231998650, 22 Dec 2026): when the business saved store_settings.weekly_hours, the pack carries {"weekly": ...} and the call reads it per day; otherwise
the hours are NOT KNOWN (23 Dec 2026): the old keys are the outgoing calling hours (Mon to Sat 10:00 to 19:00 at Lakshmi Narasimha Silks), never the shop's. The shop had saved every day 09:00 to 19:00 and a caller at 09:30 or on Sunday heard "closed"."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.telephony import fact_pack as fp

IST = fp.IST
EVERY_DAY = {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
OLD = {"days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}


def line(hours: Any, when: datetime, holidays: tuple[str, ...] = ()) -> str:
    texts = [f["text"] for f in fp.build({"hours": hours, "holidays": list(holidays)}, now=when).facts if f["kind"] == "hours"]
    return texts[0] if texts else ""


def test_the_shops_every_day_9_to_19_is_said_and_9_30_on_a_wednesday_is_open() -> None:
    text = line({"weekly": EVERY_DAY}, datetime(2026, 12, 23, 9, 30, tzinfo=IST))
    assert text.startswith("Business hours (India time): Monday to Sunday, 9:00 to 19:00.") and "so the business is OPEN" in text


def test_sunday_morning_is_open_and_the_evening_after_19_is_closed() -> None:
    assert "OPEN" in line({"weekly": EVERY_DAY}, datetime(2026, 12, 27, 10, 0, tzinfo=IST))
    assert "so the business is CLOSED" in line({"weekly": EVERY_DAY}, datetime(2026, 12, 27, 19, 0, tzinfo=IST))


def test_without_saved_hours_they_are_not_known_and_the_calling_hours_are_never_said() -> None:
    for hours in (OLD, None, {}):
        text = line(hours, datetime(2026, 12, 23, 9, 30, tzinfo=IST))
        assert text == fp.HOURS_UNKNOWN and "10:00" not in text and "calls back" in text
    assert not [f for f in fp.build({"notes": "x"}).facts if f["kind"] == "hours"] and fp.build(None).facts == ()


def test_days_with_different_hours_and_a_closed_day_are_each_said() -> None:
    week = {**EVERY_DAY, "sat": {"open": "10:00", "close": "14:00"}, "sun": None}
    text = line({"weekly": week}, datetime(2026, 12, 27, 11, 0, tzinfo=IST))   # a Sunday
    assert "Monday to Friday, 9:00 to 19:00; Saturday, 10:00 to 14:00; closed on Sunday." in text and "CLOSED" in text
    assert "OPEN" in line({"weekly": week}, datetime(2026, 12, 26, 13, 59, tzinfo=IST))   # Saturday 13:59


def test_two_neighbouring_days_and_a_split_week_read_naturally() -> None:
    week = {d: None for d in EVERY_DAY} | {"mon": {"open": "09:00", "close": "13:00"}, "tue": {"open": "09:00", "close": "13:00"}, "thu": {"open": "09:00", "close": "13:00"}}
    assert "Monday and Tuesday, 9:00 to 13:00; Thursday, 9:00 to 13:00; closed on Wednesday, Friday, Saturday, Sunday." in line({"weekly": week}, datetime(2026, 12, 23, 10, 0, tzinfo=IST))


def test_a_holiday_closes_even_inside_the_hours() -> None:
    text = line({"weekly": EVERY_DAY}, datetime(2026, 12, 25, 11, 0, tzinfo=IST), ("2026-12-25",))
    assert "CLOSED (today is a holiday)" in text


def test_a_broken_or_empty_week_says_no_hours_rather_than_wrong_ones() -> None:
    for week in (None, {}, {d: None for d in EVERY_DAY}, {"mon": {"open": "nine", "close": "19:00"}}, {"mon": {"open": "19:00", "close": "09:00"}}, "every day"):
        assert line({"weekly": week}, datetime(2026, 12, 23, 9, 30, tzinfo=IST)) == fp.HOURS_UNKNOWN, week


def test_closing_at_midnight_is_allowed() -> None:
    week = {**EVERY_DAY, "wed": {"open": "18:00", "close": "24:00"}}
    assert "OPEN" in line({"weekly": week}, datetime(2026, 12, 23, 23, 30, tzinfo=IST))


def test_the_shops_saved_week_mon_to_sat_9_to_19_sunday_closed() -> None:
    """Lakshmi Narasimha Silks as saved on 22 Dec: Monday to Saturday 09:00 to 19:00, closed on Sunday."""
    week = {**EVERY_DAY, "sun": None}
    wednesday_930 = line({"weekly": week}, datetime(2026, 12, 23, 9, 30, tzinfo=IST))
    assert wednesday_930.startswith("Business hours (India time): Monday to Saturday, 9:00 to 19:00; closed on Sunday.") and "so the business is OPEN" in wednesday_930
    assert "so the business is CLOSED" in line({"weekly": week}, datetime(2026, 12, 27, 11, 0, tzinfo=IST)), "Sunday is closed"
    assert "so the business is CLOSED" in line({"weekly": week}, datetime(2026, 12, 23, 8, 59, tzinfo=IST)), "before 09:00"


def test_a_closed_date_from_the_hours_form_closes_the_shop_that_day() -> None:
    """Review of 22 Dec: the owner closes 25 Dec on the same form; a caller at 11:00 must hear CLOSED, not OPEN."""
    hours = {"weekly": EVERY_DAY, "closed_dates": ["2026-12-25", "2027-06-01"], "days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}
    pack = fp.build({"hours": hours}, now=datetime(2026, 12, 25, 11, 0, tzinfo=IST))
    texts = [f["text"] for f in pack.facts if f["kind"] == "hours"]
    assert "so the business is CLOSED (today is a holiday)" in texts[0]
    assert any("2026-12-25" in t for t in texts[1:]) and not any("2027-06-01" in t for t in texts), "only dates within the next 60 days are listed"


def test_the_pack_keeps_the_old_keys_beside_weekly_and_the_weekly_hours_win() -> None:
    both = {"weekly": EVERY_DAY, "days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}
    assert line(both, datetime(2026, 12, 27, 10, 0, tzinfo=IST)).startswith("Business hours (India time): Monday to Sunday, 9:00 to 19:00.")
    old_reader_view = {k: v for k, v in both.items() if k != "weekly"}   # a shop that saved no week: only the outgoing calling hours are there
    assert line(old_reader_view, datetime(2026, 12, 23, 11, 0, tzinfo=IST)) == fp.HOURS_UNKNOWN
