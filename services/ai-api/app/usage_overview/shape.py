"""The pure part of the Usage overview: each source's own numbers become plain ones. A number that does not exist is None with a reason word, NEVER a made-up 0.

Reason words (closed): `off` (the part is not switched on here), `not_tracked` (nothing keeps this number yet), `unavailable` (the source did not answer just now)."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def minutes(seconds: Any) -> float | None:
    """Seconds as minutes, one decimal. None when it is not a number."""
    n = _int(seconds)
    return None if n is None or n < 0 else round(n / 60, 1)


def rupees(paise: Any) -> float | None:
    n = _int(paise)
    return None if n is None else round(n / 100, 2)


def ai_section(percent: dict[str, Any] | None, today: dict[str, Any] | None) -> dict[str, Any]:
    """`percent` is GET ai-usage (today_percent, month_percent, state); `today` is GET ai-usage/today (spent_paise). Both None: unavailable."""
    if percent is None and today is None:
        return {"today_percent": None, "month_percent": None, "spent_today_rupees": None, "state": None, "reason": "unavailable"}
    return {
        "today_percent": _int((percent or {}).get("today_percent")), "month_percent": _int((percent or {}).get("month_percent")),
        "spent_today_rupees": rupees((today or {}).get("spent_paise")), "state": (percent or {}).get("state"), "reason": None,
    }


def talking_section(ledger_used_seconds: int | None, day_limit_seconds: int | None, notes: dict[str, Any] | None, ledger_month_seconds: int | None = None) -> dict[str, Any]:
    """Talking minutes: Live talk and typing by voice share one ledger; `live_month_minutes` is the ledger's own month (read since migration 20261231997000), `month_minutes` that plus the voice notes' month, and None with `not_tracked` while either half cannot be read; voice notes keep their own day and month."""
    notes_today, notes_month = minutes((notes or {}).get("today_seconds")), minutes((notes or {}).get("month_seconds"))
    ledger_today = minutes(ledger_used_seconds)
    if ledger_today is None and notes is None:
        return {"today_minutes": None, "day_limit_minutes": None, "month_minutes": None, "live_month_minutes": minutes(ledger_month_seconds), "voice_notes_today_minutes": None, "voice_notes_month_minutes": None, "reason": "unavailable"}
    today = None if ledger_today is None else round(ledger_today + (notes_today or 0.0), 1)
    ledger_month = minutes(ledger_month_seconds)
    month = None if ledger_month is None or notes_month is None else round(ledger_month + notes_month, 1)   # Live talk and typing, plus voice notes: both halves or neither
    reason = None if today is not None and month is not None else ("not_tracked" if today is not None else "unavailable")
    return {
        "today_minutes": today, "day_limit_minutes": minutes(day_limit_seconds), "month_minutes": month, "live_month_minutes": ledger_month,
        "voice_notes_today_minutes": notes_today, "voice_notes_month_minutes": notes_month, "reason": reason,
    }


def calls_section(by_employee_30: dict[str, Any] | None) -> dict[str, Any]:
    """Call minutes of the last 30 days: the sum over the team (the only call-minute number readable without the pricing switches)."""
    if by_employee_30 is None:
        return {"last_30_days_minutes": None, "reason": "unavailable"}
    total = 0.0
    for e in by_employee_30.get("employees") or []:
        n = e.get("minutes")
        if isinstance(n, (int, float)) and not isinstance(n, bool):
            total += float(n)
    return {"last_30_days_minutes": round(total, 1), "reason": None}


def team_section(by_employee: dict[str, Any] | None, days: int) -> dict[str, Any]:
    if by_employee is None:
        return {"days": days, "items": None, "reason": "unavailable"}
    items = [
        {"name": str(e.get("name") or ""), "role": e.get("role"), "calls": _int(e.get("calls")), "minutes": e.get("minutes") if isinstance(e.get("minutes"), (int, float)) and not isinstance(e.get("minutes"), bool) else None, "spent_rupees": rupees(e.get("spent_paise"))}
        for e in by_employee.get("employees") or []
    ]
    return {"days": days, "items": items, "reason": None}
