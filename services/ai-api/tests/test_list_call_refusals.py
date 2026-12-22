"""RC-LIST1-B (c), in one place: a "Call people" list call (an approved task, purpose sales_followup, placed by app/telephony/plivo_tasks.py) to a person who has no written request in time, no phone consent, is on the
do-not-call lists, is over the weekly limit, or falls outside 10:00 to 21:00 IST is NOT made, in live mode on a real line. The gate (app/telephony/gate.check_outbound) decides every list call: plivo_tasks places through
PlivoOutbound.place, and tests/test_list_calls.py shows the person is handed to the gate and a refusal skips the person with its word. The database's own hours check of the list claim is pgTAP 435 (B3, B4)."""

# ruff: noqa: E501
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.telephony import gate
from app.telephony.gate import Allowed, Hours, OutboundFacts, Refused, Settings

IST = ZoneInfo("Asia/Kolkata")
TUESDAY_11 = datetime(2026, 12, 29, 11, 0, tzinfo=IST)
LIVE = Settings(mode="live", live_confirmed=True, outbound=True, outbound_real=True)
OPENING = "నమస్కారం అండీ, Stack19 నుంచి మాట్లాడుతున్నాం, ఒక్క నిమిషం మాట్లాడొచ్చా?"


def list_call(**kw: object) -> OutboundFacts:
    """A list call that may go out: approved task, a written enquiry 2 days old, phone consent, not on any list, nothing this week, inside the hours, the workspace's own verified number and accepted statement, at most 20 a day."""
    base = OutboundFacts(number="+919876543210", purpose="sales_followup", now=TUESDAY_11, hours=Hours(days=[1, 2, 3, 4, 5, 6, 7], from_minute=10 * 60, to_minute=21 * 60), approval="task", approval_valid=True,
                         proof_of_request=True, enquiry_age_days=2.0, can_contact=True, dnd="no", opening_line=OPENING, say_ai=False, own_number_verified=True, usage_ack=True, daily_cap=20)
    return replace(base, **kw)  # type: ignore[arg-type]


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 29, hour, minute, tzinfo=IST)


def test_the_baseline_list_call_may_go_out() -> None:
    assert isinstance(gate.check_outbound(LIVE, list_call()), Allowed)


@pytest.mark.parametrize(("change", "why"), [
    # no written request in time
    ({"proof_of_request": None, "enquiry_age_days": None}, "no_proof_of_request"),
    ({"proof_of_request": None, "enquiry_age_days": 8.0}, "enquiry_too_old"),
    # no phone consent
    ({"can_contact": False}, "no_consent"),
    # do-not-call: our STOP list, and the national do-not-disturb register
    ({"suppressed": True}, "suppressed"),
    ({"dnd": "yes"}, "dnd"),
    # over the weekly limit (one call a week to a person)
    ({"calls_to_contact_this_week": 1}, "weekly_limit"),
    # outside 10:00 to 21:00 IST
    ({"now": at(9, 59)}, "outside_window"),
    ({"now": at(21, 0)}, "outside_window"),
    ({"now": at(22, 30)}, "outside_window"),
    # RC-OUT1, kept by RC-LIST1-B: at most 20 a day, the own verified number, the accepted usage statement
    ({"calls_today": 20}, "daily_cap"),
    ({"own_number_verified": False}, "no_own_number"),
    ({"usage_ack": False}, "usage_not_accepted"),
])
def test_a_list_call_to_this_person_is_not_made(change: dict[str, object], why: str) -> None:
    out = gate.check_outbound(LIVE, list_call(**change))
    assert isinstance(out, Refused) and out.reason == why, out


def test_the_workspaces_own_shorter_hours_narrow_the_window_never_widen_it() -> None:
    assert gate.check_outbound(LIVE, list_call(now=at(20, 30), hours=Hours(days=[1, 2, 3, 4, 5, 6, 7], from_minute=10 * 60, to_minute=20 * 60))) == Refused("outside_hours")
    assert gate.check_outbound(LIVE, list_call(now=at(9, 30), hours=Hours(days=[1, 2, 3, 4, 5, 6, 7], from_minute=8 * 60, to_minute=22 * 60))) == Refused("outside_window")


def test_every_edge_of_the_window_by_the_minute() -> None:
    for hour, minute, ok in ((10, 0, True), (20, 59, True), (9, 59, False), (21, 0, False)):
        assert isinstance(gate.check_outbound(LIVE, list_call(now=at(hour, minute))), Allowed) is ok, (hour, minute)
