"""The phone number's next rent next to the balance (audit 22 Dec, item 12: "Rs 499 is due on 18 January. Add Rs 411 before then to keep your number"). DISPLAY ONLY: made from what the screens already
read (the numbers list's `monthly_price_paise` and `paid_until`, the wallet's balance, the exempt flag); it charges, holds and changes nothing. The rent itself is the database's (public.number_rent_renew takes
`price` from the credits when `paid_until` has passed, nothing for a billing-exempt workspace)."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")


def _when(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            got = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return got if got.tzinfo is not None else got.replace(tzinfo=INDIA)
    return None


def rent_outlook(numbers: list[dict[str, Any]], balance_paise: int | None, *, exempt: bool, owed_paise: int = 0, today: date | None = None) -> dict[str, Any]:
    """{next_rent_paise, next_rent_due_on, rent_shortfall_paise}. The next rent = the numbers that renew on the earliest `paid_until` (the same day in India), their monthly prices added up; the shortfall = what
    the balance lacks for it (0 when it is enough). All null / 0 when no number renews with a known date (the monthly rent not on yet), for a billing-exempt workspace (never charged), or without a balance."""
    # owed (23 Dec 2026, review of #1713): a top-up pays an open debt FIRST (pricing.credit), so what must be added = rent + owed - balance, never below 0; with Rs 50 owed and Rs 0 left the
    # screen says "Add Rs 549", not "Add Rs 499". rent_overdue: the due day is already past in India (number_rent_renew leaves paid_until in the past during the grace, then holds the number)
    empty: dict[str, Any] = {"next_rent_paise": None, "next_rent_due_on": None, "rent_shortfall_paise": 0, "rent_overdue": False}
    if exempt:
        return empty
    due: list[tuple[date, int]] = []
    for n in numbers:
        when = _when(n.get("paid_until"))
        price = n.get("monthly_price_paise")
        if when is None or n.get("renews") is False or not isinstance(price, int) or isinstance(price, bool) or price <= 0:
            continue
        due.append((when.astimezone(INDIA).date(), price))
    if not due:
        return empty
    first = min(d for d, _ in due)
    total = sum(p for d, p in due if d == first)
    owed = owed_paise if isinstance(owed_paise, int) and not isinstance(owed_paise, bool) and owed_paise > 0 else 0
    short = max(0, total + owed - balance_paise) if isinstance(balance_paise, int) and not isinstance(balance_paise, bool) else 0
    now_day = today or datetime.now(INDIA).date()
    return {"next_rent_paise": total, "next_rent_due_on": first.isoformat(), "rent_shortfall_paise": short, "rent_overdue": first < now_day}
