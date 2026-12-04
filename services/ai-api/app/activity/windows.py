"""The windows in force, as data (2 Dec 2026; docs/contracts/activity-limits.md): `GET /limits` adds `legal` (the fixed legal calling window) and `effective` (what is really allowed, per kind), computed from the json the database already gives (`app.limits_json`), so the web can show ONE line.

* MESSAGES: one window, the outbox quiet hours (`outbox_settings.quiet_start_hour` to `quiet_end_hour`): messages go only OUTSIDE it. There is nothing to intersect.
* CALLS: the hours the claim stage uses (`app.outreach_hours`: call-settings hours, else the assistant's call hours, else Mon-Sat 10:00 to 19:00: this is `quiet_hours.calls`), cut to the fixed legal window 10:00 to 21:00.
* NOT in `effective` (they are per employee or per kind of call, and the notes say so): an AI employee's own hours (they hold only the task calls that employee makes), and incoming calls, which are answered at any hour.
A read-only view: nothing here changes what the system does; it states what the code does today. A closed word in `notes` says which exceptions apply."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

LEGAL_FROM_MINUTE, LEGAL_TO_MINUTE = 10 * 60, 21 * 60   # the fixed legal window for outbound calls (TRAI): 10:00 to 21:00
NOTES = ("employee_hours_hold_their_task_calls", "incoming_calls_are_answered_at_any_hour")


class LegalCalls(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_minute: int
    to_minute: int
    source: Literal["law"]


class LegalOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calls: LegalCalls


class EffectiveMessages(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quiet_start_hour: int
    quiet_end_hour: int
    source: str


class EffectiveCalls(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: list[int]
    from_minute: int
    to_minute: int
    holidays: list[Any]
    narrowed_by: str   # "law" when the legal window cut the stored hours; else where the hours come from (call_settings, assistant, default ...)


class EffectiveOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: EffectiveMessages
    calls: EffectiveCalls
    notes: list[Literal["employee_hours_hold_their_task_calls", "incoming_calls_are_answered_at_any_hour"]]


class LimitsOut(BaseModel):
    """The limits the database gives (`app.limits_json`: every key passes through) plus the two read-only views below. Only the new keys are strict."""

    model_config = ConfigDict(extra="allow")
    legal: LegalOut
    effective: EffectiveOut


def legal() -> dict[str, Any]:
    return {"calls": {"from_minute": LEGAL_FROM_MINUTE, "to_minute": LEGAL_TO_MINUTE, "source": "law"}}


def _minute(value: Any, default: int) -> int:
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else default


def effective(raw: dict[str, Any]) -> dict[str, Any]:
    quiet: dict[str, Any] = raw["quiet_hours"] if isinstance(raw.get("quiet_hours"), dict) else {}
    messages: dict[str, Any] = quiet["messages"] if isinstance(quiet.get("messages"), dict) else {}
    calls: dict[str, Any] = quiet["calls"] if isinstance(quiet.get("calls"), dict) else {}
    start, end = _minute(messages.get("start_hour"), 21), _minute(messages.get("end_hour"), 9)
    opens, closes = _minute(calls.get("from_minute"), LEGAL_FROM_MINUTE), _minute(calls.get("to_minute"), LEGAL_TO_MINUTE)
    lo, hi = max(opens, LEGAL_FROM_MINUTE), min(closes, LEGAL_TO_MINUTE)
    if lo >= hi:   # nothing is allowed (the stored hours lie outside the legal window): say so with an empty window
        lo = hi = LEGAL_FROM_MINUTE
    narrowed_by = "law" if (lo, hi) != (opens, closes) else str(calls.get("source") or "call_hours")
    days = [d for d in calls.get("days") or [] if isinstance(d, int) and not isinstance(d, bool)]
    return {
        "messages": {"quiet_start_hour": start, "quiet_end_hour": end, "source": str(messages.get("source") or "outbox_settings")},
        "calls": {"days": days, "from_minute": lo, "to_minute": hi, "holidays": calls.get("holidays") if isinstance(calls.get("holidays"), list) else [], "narrowed_by": narrowed_by},
        "notes": list(NOTES),
    }


def with_windows(raw: dict[str, Any]) -> dict[str, Any]:
    out = dict(raw)
    out["legal"] = legal()
    out["effective"] = effective(raw)
    return out
