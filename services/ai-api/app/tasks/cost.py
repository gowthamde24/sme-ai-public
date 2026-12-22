"""What a task is estimated to cost (job DR B1). Money is computed HERE, from counts, with the rates below (an ESTIMATE: the real invoices of the phone line, the voice, the speech engine and the model decide): the model never calculates a price. Paise throughout."""

from __future__ import annotations

from typing import Any

CALL_MINUTES = 2
CALL_PAISE_PER_MINUTE = 500             # what the business pays: Rs 5 a minute, in 30-second steps (21 Dec 2026; before it was our own cost, about Rs 4.90)
MESSAGE_PAISE = 60                       # a WhatsApp message: the template price is NOT confirmed yet
CAP_MARGIN_NUMERATOR, CAP_MARGIN_DENOMINATOR = 12, 10   # the default cap is the estimate plus 20 percent
BASIS = f"estimate: a call minute ₹{CALL_PAISE_PER_MINUTE / 100:.2f}, charged in 30-second steps, a WhatsApp message about ₹{MESSAGE_PAISE / 100:.2f} (not confirmed), before GST"


def estimate(contacts: int, channel: str, follow_up_kind: str) -> dict[str, Any]:
    calls = contacts if channel in ("call", "both") else 0
    messages = contacts if channel in ("whatsapp", "both") else 0
    if channel == "call" and follow_up_kind == "whatsapp_summary":
        messages = contacts
    minutes = calls * CALL_MINUTES
    cost = minutes * CALL_PAISE_PER_MINUTE + messages * MESSAGE_PAISE
    return {"contacts": contacts, "calls": calls, "messages": messages, "minutes": minutes, "cost_paise": cost, "basis": BASIS}


def default_cap(estimated_paise: int) -> int:
    return (estimated_paise * CAP_MARGIN_NUMERATOR + CAP_MARGIN_DENOMINATOR - 1) // CAP_MARGIN_DENOMINATOR
