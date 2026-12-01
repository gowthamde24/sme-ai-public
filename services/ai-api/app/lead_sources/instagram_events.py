"""Reads Meta's Instagram webhook (`"object": "instagram"` on the app's one webhook address). Two documented envelopes are accepted: `entry[].messaging[]` and `entry[].changes[]` with field
`messages`. Only messages are read: read receipts, reactions, postbacks and notices without a message are left out, and so is a message a person sent to their own account. Anything malformed is
skipped, never raised: one bad piece must not stop the others, and must not make Meta send the delivery again for days. Every value that goes on is already in the shape the database takes."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

_ID = re.compile(r"[0-9]{1,32}")
_KIND = re.compile(r"[a-z_]{2,30}")
MAX_TEXT = 4096
MAX_MID = 600
MAX_EVENTS = 500   # one delivery


@dataclass(frozen=True)
class Event:
    what: Literal["inbound", "echo", "unsent"]
    ig_id: str                       # the business's account
    mid: str
    other: str = field(default="", repr=False)   # the customer's id for this account (inbound: who wrote; echo: who it went to)
    kind: str = "text"
    text: str | None = field(default=None, repr=False)
    sent_at: str | None = None


def _digits(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = str(value)
    return text if _ID.fullmatch(text) else None


def _when(value: object) -> str | None:
    """Meta's time in milliseconds (seconds in one envelope): ISO 8601, or None when it is not a believable time."""
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    seconds = value / 1000 if value > 100_000_000_000 else float(value)
    if not 1_500_000_000 <= seconds <= 4_000_000_000:
        return None
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def _kind_and_text(message: dict[str, Any]) -> tuple[str, str | None]:
    text = message.get("text")
    text = text[:MAX_TEXT] if isinstance(text, str) and text.strip() else None
    if message.get("is_unsupported") is True:
        return "unsupported", text
    attachments = message.get("attachments")
    if isinstance(attachments, list) and attachments:
        first = attachments[0] if isinstance(attachments[0], dict) else {}
        word = str(first.get("type") or "").lower()
        return (word if _KIND.fullmatch(word) else "attachment"), text
    return "text", text


def _one(ig_id: str, item: Any) -> Event | None:
    if not isinstance(item, dict):
        return None
    message = item.get("message")
    sender = _digits(item["sender"].get("id")) if isinstance(item.get("sender"), dict) else None
    recipient = _digits(item["recipient"].get("id")) if isinstance(item.get("recipient"), dict) else None
    if not isinstance(message, dict) or message.get("is_self") is True or item.get("is_self") is True or sender is None or recipient is None or sender == recipient:
        return None
    mid = message.get("mid")
    if not isinstance(mid, str) or not 0 < len(mid) <= MAX_MID:
        return None
    echo = message.get("is_echo") is True
    # the direction must agree with the entry's account: a message that names neither side as this account is not this account's
    if (sender if echo else recipient) != ig_id:
        return None
    other = recipient if echo else sender
    if message.get("is_deleted") is True:
        return Event("unsent", ig_id, mid)
    kind, text = _kind_and_text(message)
    if kind == "text" and text is None:
        return None   # a notice without words or media (a hand-off note, an empty message)
    return Event("echo" if echo else "inbound", ig_id, mid, other, kind, text, _when(item.get("timestamp")))


def events_of(payload: object) -> list[Event]:
    if not isinstance(payload, dict) or payload.get("object") != "instagram" or not isinstance(payload.get("entry"), list):
        return []
    found: list[Event] = []
    for entry in payload["entry"]:
        ig_id = _digits(entry.get("id")) if isinstance(entry, dict) else None
        if ig_id is None:
            continue
        messaging = entry.get("messaging")
        changes = entry.get("changes")
        items = list(messaging) if isinstance(messaging, list) else []
        if isinstance(changes, list):
            items += [c.get("value") for c in changes if isinstance(c, dict) and c.get("field") == "messages"]
        for item in items:
            event = _one(ig_id, item)
            if event is not None:
                found.append(event)
                if len(found) >= MAX_EVENTS:
                    return found
    return found
