"""Every payment that falls due in the next 31 days, for the balance card (23 Dec 2026). DISPLAY ONLY: nothing is charged, held or changed here; the money is the database's (number_rent_renew, extra_lines_renew).

Two kinds: `number` (a phone number's month: numbers_list) and `channel` (one more call at once: extra_lines_get). Until now the card knew only the numbers renewing on the earliest day
(rent_outlook.py), so it could say "your balance covers it" with a second payment two days later. A payment falls on the day the paid month ends (India); when the month after it ends inside the 31 days too, that
second payment is in the list as well. For a LATE payment the following one is not known (its new month starts from the old day or from the day it is paid), so it is not listed.
Left out, as the renewals leave them out: a number that does not renew, a channel that was cancelled, ended, or is not set up yet, a price of 0, and everything for a billing-exempt workspace.

  soon    what is due up to 7 days from today, late ones included: the sum and what the balance lacks for it
  later   the first day after those 7 days (within 31) on which something is due, and what the balance lacks for everything due up to and with that day; null while something is late (see above)

A read that failed is SAID (`complete` false), never shown as "nothing due"."""

# ruff: noqa: E501

from __future__ import annotations

from calendar import monthrange
from datetime import UTC, date, datetime
from typing import Any

from app.pricing.rent_outlook import INDIA, _when

WINDOW_DAYS = 31
SOON_DAYS = 7


def _paise(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _month_later(when: datetime) -> datetime:
    """The database's `+ interval '1 month'` (in UTC, the last day of a shorter month)."""
    at = when.astimezone(UTC)
    year, month = (at.year + 1, 1) if at.month == 12 else (at.year, at.month + 1)
    return at.replace(year=year, month=month, day=min(at.day, monthrange(year, month)[1]))


def _entries(kind: str, paid_until: Any, price: Any, today: date) -> list[dict[str, Any]]:
    when, paise = _when(paid_until), _paise(price)
    if when is None or not paise:
        return []
    days = [when.astimezone(INDIA).date()]
    if days[0] >= today:
        days.append(_month_later(when).astimezone(INDIA).date())
    return [{"kind": kind, "due_on": day, "amount_paise": paise, "overdue": day < today} for day in days if (day - today).days <= WINDOW_DAYS]


def _channel_renews(line: dict[str, Any]) -> bool:
    """As public.extra_lines_renew: only a channel that is set up ('bought') is renewed; a cancelled one ends with its paid month."""
    return line.get("channel_state") == "bought" and line.get("status") in ("active", "grace", "paused") and line.get("cancel_at_period_end") is not True


def _group(items: list[dict[str, Any]], needed: int, balance: int, owed: int) -> dict[str, Any] | None:
    if not items:
        return None
    return {"due_on": items[0]["due_on"].isoformat(), "last_due_on": items[-1]["due_on"].isoformat(), "amount_paise": sum(i["amount_paise"] for i in items),
            "shortfall_paise": max(0, needed + owed - balance), "overdue": any(i["overdue"] for i in items), "kinds": sorted({i["kind"] for i in items}, reverse=True)}


def payments_due(numbers: list[dict[str, Any]] | None, lines: list[dict[str, Any]] | None, balance_paise: int, *, exempt: bool, owed_paise: int = 0, today: date | None = None) -> dict[str, Any]:
    """{complete, items, soon, later}. `numbers` / `lines` None = that read failed. A top-up pays an open debt first, so what is owed is part of what is lacking (as rent_outlook)."""
    if exempt:
        return {"complete": True, "items": [], "soon": None, "later": None}
    day = today or datetime.now(INDIA).date()
    found = [i for n in numbers or [] if n.get("renews") is not False for i in _entries("number", n.get("paid_until"), n.get("monthly_price_paise"), day)]
    found += [i for x in lines or [] if _channel_renews(x) for i in _entries("channel", x.get("paid_until"), x.get("price_paise"), day)]
    items = sorted(found, key=lambda i: (i["due_on"], i["kind"] == "channel"))
    soon = [i for i in items if (i["due_on"] - day).days <= SOON_DAYS]
    rest = items[len(soon):]
    later = [] if any(i["overdue"] for i in soon) else [i for i in rest if i["due_on"] == rest[0]["due_on"]]
    owed, first = _paise(owed_paise), sum(i["amount_paise"] for i in soon)
    return {"complete": numbers is not None and lines is not None, "items": [{**i, "due_on": i["due_on"].isoformat()} for i in items],
            "soon": _group(soon, first, balance_paise, owed), "later": _group(later, first + sum(i["amount_paise"] for i in later), balance_paise, owed)}
