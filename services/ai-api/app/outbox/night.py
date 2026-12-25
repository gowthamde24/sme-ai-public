"""A message that waits for the end of the business's quiet hours, and the time it goes, in words (owner, 25 Dec 2026: at 23:44 the assistant said "in 30 seconds" and the message then waited for the morning).

The DATABASE decides when a message goes (migration 20261231998825); here its time is only recognised and said. The te / hi / kn words are DRAFTS: no native speaker has read them."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any, Literal

IST = timezone(timedelta(hours=5, minutes=30))


def _moment(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        found = value
    else:
        try:
            found = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return found if found.tzinfo is not None else found.replace(tzinfo=UTC)


def due_by(scheduled_for: Any, moment: datetime) -> bool:
    at = _moment(scheduled_for) if scheduled_for else None
    return at is None or at <= moment


def goes_at(status: Any, scheduled_for: Any, now: datetime | None = None) -> datetime | None:
    """The morning a queued message waits for, else None. The same rule as `app.outbox_goes_at`: quiet hours end on a whole hour from 7 to 10 India time, and nothing else is scheduled for such an exact moment."""
    at = _moment(scheduled_for) if status == "queued" and scheduled_for else None
    if at is None or at <= (now or datetime.now(UTC)):
        return None
    local = at.astimezone(IST)
    return at if 7 <= local.hour <= 10 and (local.minute, local.second, local.microsecond) == (0, 0, 0) else None


WINDOW = ("template_required", "window_closed")   # the customer's 24 hours are over and no approved template fits


def hold_reason(status: Any, failure_code: Any, at: datetime | None, stopped: str | None) -> Literal["quiet_hours", "window_closed"] | None:
    """The same two words as `app.outbox_hold_reason`."""
    if (status == "queued" and stopped in WINDOW) or (status == "failed" and failure_code in WINDOW):
        return "window_closed"
    return "quiet_hours" if at is not None else None


def iso(at: datetime | None) -> str | None:
    return at.astimezone(UTC).isoformat().replace("+00:00", "Z") if at is not None else None


_DAY = {
    "en": {1: "tomorrow", 0: "today", -1: "yesterday"},
    "te": {1: "రేపు", 0: "ఈ రోజు", -1: "నిన్న"},
    "hi": {1: "कल", 0: "आज", -1: "कल"},
    "kn": {1: "ನಾಳೆ", 0: "ಇಂದು", -1: "ನಿನ್ನೆ"},
}
_PART = {   # morning, afternoon, evening, night
    "en": ("in the morning", "in the afternoon", "in the evening", "at night"),
    "te": ("ఉదయం", "మధ్యాహ్నం", "సాయంత్రం", "రాత్రి"),
    "hi": ("सुबह", "दोपहर", "शाम", "रात"),
    "kn": ("ಬೆಳಿಗ್ಗೆ", "ಮಧ್ಯಾಹ್ನ", "ಸಂಜೆ", "ರಾತ್ರಿ"),
}
_SAY = {"en": "{day} at {clock} {part}", "te": "{day} {part} {clock} గంటలకు", "hi": "{day} {part} {clock} बजे", "kn": "{day} {part} {clock} ಗಂಟೆಗೆ"}
_DATE = {"en": "on {d} {month}", "te": "{d}/{m} న", "hi": "{d}/{m} को", "kn": "{d}/{m} ರಂದು"}


def said(at: datetime, language: str, now: datetime | None = None) -> str:
    """"tomorrow at 9:00 in the morning", "today at 2:05 in the afternoon", India time. A language without its own words gets the English ones."""
    lang = language if language in _SAY else "en"
    local, today = at.astimezone(IST), (now or datetime.now(UTC)).astimezone(IST).date()
    day = _DAY[lang].get((local.date() - today).days) or _DATE[lang].format(d=local.day, m=local.month, month=local.strftime("%B"))
    part = _PART[lang][0 if 4 <= local.hour < 12 else 1 if 12 <= local.hour < 16 else 2 if 16 <= local.hour < 20 else 3]
    return _SAY[lang].format(day=day, clock=f"{local.hour % 12 or 12}:{local.minute:02d}", part=part)
