"""One WhatsApp confirmation of a booked visit, as the worker hands it to the database (VISIT_CONFIRM_WHATSAPP): the same call from the tick (app/scheduler/tick.py) and from the chat right after a booking
(app/autoreply/booking.py). The database decides whether it goes and how."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.visits import confirm_texts


def visit_confirmation_id(visit_id: uuid.UUID, starts_at: datetime, set_at: str, language: str, *, again: bool = False) -> uuid.UUID:
    """One message for one booked time, however many workers ask; a visit that was moved away and back again is a new booking of that time (`set_at`). `again`: the one new attempt after WhatsApp did not deliver the first, a message of its own."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"sme-ai-visit-booked:{visit_id}:{starts_at.isoformat()}:{set_at}:{language}{':again' if again else ''}")


def send_args(tenant_id: uuid.UUID, item: dict[str, Any], *, moved: bool = False) -> dict[str, Any]:
    """The arguments of public.scheduler_visit_confirmation_send for one row of public.scheduler_visit_confirmations_due."""
    visit_id = uuid.UUID(str(item["visit_id"]))
    starts_at = datetime.fromisoformat(str(item["starts_at"]).replace("Z", "+00:00"))
    if starts_at.tzinfo is None:
        raise ValueError("unexpected confirmation")
    language = confirm_texts.language_of(str(item.get("language") or "en"))
    return {
        "p_tenant_id": str(tenant_id),
        "p_visit_id": str(visit_id),
        "p_starts_at": starts_at.isoformat(),
        "p_message_id": str(visit_confirmation_id(visit_id, starts_at, str(item.get("time_set_at") or ""), language, again=item.get("attempt") == 2)),
        "p_body": confirm_texts.render(language, starts_at, business=item.get("business"), address=item.get("address"), maps_url=item.get("maps_url"), moved=moved or item.get("moved") is True),
        "p_language": language,
        "p_uncertain": not confirm_texts.is_approved(language),
    }
