"""The India calendar day of a moment. An Indian tax invoice carries the India date (the financial year of its number already comes from Asia/Kolkata in the database), so a payment at 04:02 IST on 16 Dec
(22:32 UTC on 15 Dec) is dated 16 Dec in the receipt e-mail, its PDF and the credit note. India has no daylight saving, so a fixed +05:30 offset is exact (and needs no time-zone database in the image)."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def india_day(moment: datetime) -> date:
    """The date in India of `moment` (a moment without a zone is read as UTC, the way the database hands it over)."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(IST).date()
