"""The pure part of the overview: each family's own words become ONE state and ONE closed reason word (docs/contracts/connectors-v2.md).

No I/O here. A word nobody knows becomes `other`, never an error: the page must always open.
"""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any, Literal

State = Literal["not_connected", "connected", "needs_attention"]
Group = Literal["in", "out", "calendar"]
REASONS = ("signin_again", "not_shared", "key_rejected", "address_changed", "no_tick_box", "paused", "slow", "other")

# lead-source card problem codes (app/lead_sources/cards.py) -> reason
LEAD_PROBLEMS = {
    "meta_token": "signin_again", "meta_permission": "signin_again", "meta_subscription": "signin_again", "meta_removed": "signin_again", "meta_leads_waiting": "signin_again",
    "source_paused": "paused", "key_expired": "key_rejected", "sheet_needs_attention": "not_shared", "consent_required": "no_tick_box", "slow": "slow", "down": "slow",
}
# crm-push last_test.reason (docs/contracts/crm-push.md) -> reason
CRM_REASONS = {
    "auth": "key_rejected", "rejected": "key_rejected", "no_secret": "key_rejected", "config": "key_rejected",
    "timeout": "slow", "server": "slow", "rate_limited": "slow",
}
# calendar last_error_code words -> reason (anything else is `other`)
CALENDAR_ERRORS = {"revoked": "signin_again", "needs_reconnect": "signin_again", "invalid_grant": "signin_again", "vendor_down": "slow", "timeout": "slow"}


def item(item_id: str, group: Group, state: State, *, received_7d: int | None = None, reason: str | None = None, available: bool = True) -> dict[str, Any]:
    """One row of the overview. `reason` only with `needs_attention`; an unknown word is `other`."""
    if state != "needs_attention":
        reason = None
    elif reason not in REASONS:
        reason = "other"
    return {"id": item_id, "group": group, "state": state, "received_7d": received_7d, "reason": reason, "available": available}


def lead_item(card: dict[str, Any]) -> dict[str, Any]:
    """A lead-source card (`GET lead-sources/cards`). `coming_soon` and an unavailable card are not drawn by the page."""
    kind = str(card.get("kind") or "unknown")
    if card.get("status") == "coming_soon" or card.get("available") is False:
        return item(f"in:{kind}", "in", "not_connected", available=False)
    received = card.get("received_7d")
    received_7d = received if isinstance(received, int) and not isinstance(received, bool) else None
    state = str(card.get("state") or card.get("status") or "not_connected")
    problem: dict[str, Any] = card["problem"] if isinstance(card.get("problem"), dict) else {}
    if state in ("connected", "waiting"):
        return item(f"in:{kind}", "in", "connected", received_7d=received_7d)
    if state == "paused":
        return item(f"in:{kind}", "in", "needs_attention", received_7d=received_7d, reason="paused")
    if state == "needs_attention":
        return item(f"in:{kind}", "in", "needs_attention", received_7d=received_7d, reason=LEAD_PROBLEMS.get(str(problem.get("code")), "other"))
    return item(f"in:{kind}", "in", "not_connected", received_7d=received_7d)


def crm_reason(card: dict[str, Any]) -> str | None:
    """Why a results connector needs a look, in the closed set; None when it is fine or not connected. The CRM list carries this itself (a failing connector explains itself without pressing Test)."""
    connection = card.get("connection") if isinstance(card.get("connection"), dict) else None
    if card.get("state") != "connected" or connection is None:
        return None
    health: dict[str, Any] = connection["health"] if isinstance(connection.get("health"), dict) else {}
    if health.get("status") != "failing":
        return None
    last: dict[str, Any] = connection["last_test"] if isinstance(connection.get("last_test"), dict) else {}
    return CRM_REASONS.get(str(last.get("reason")), "other")


def crm_item(card: dict[str, Any]) -> dict[str, Any]:
    """A results-connector card (`GET connectors/crm`). `needs_setup` is a tool WE have not registered yet: not drawn. No received count exists for these: `received_7d` is null."""
    key = str(card.get("type") or "unknown")
    state = card.get("state")
    if state == "needs_setup":
        return item(f"out:{key}", "out", "not_connected", available=False)
    connection: dict[str, Any] | None = card["connection"] if isinstance(card.get("connection"), dict) else None
    if state != "connected" or connection is None:
        return item(f"out:{key}", "out", "not_connected")
    reason = crm_reason(card)
    if reason is not None:
        return item(f"out:{key}", "out", "needs_attention", reason=reason)
    return item(f"out:{key}", "out", "connected")


def google_calendar_item(status: dict[str, Any]) -> dict[str, Any]:
    """`GET integrations/google-calendar/status`. Not configured (our Google app is missing) = not drawn."""
    if not status.get("configured"):
        return item("calendar:google", "calendar", "not_connected", available=False)
    if not status.get("connected"):
        return item("calendar:google", "calendar", "not_connected")
    if status.get("status") == "needs_reconnect":
        return item("calendar:google", "calendar", "needs_attention", reason="signin_again")
    if status.get("last_error_code"):
        return item("calendar:google", "calendar", "needs_attention", reason=CALENDAR_ERRORS.get(str(status.get("last_error_code")), "other"))
    return item("calendar:google", "calendar", "connected")


def calendar_in_item(card: dict[str, Any]) -> dict[str, Any]:
    """One of Calendly, Cal.com, Outlook (`GET calendars/connections`)."""
    kind = str(card.get("kind") or "unknown")
    state = card.get("state")
    if state == "needs_setup":
        return item(f"calendar:{kind}", "calendar", "not_connected", available=False)
    if state != "connected":
        return item(f"calendar:{kind}", "calendar", "not_connected")
    if card.get("health") == "needs_reconnect":
        return item(f"calendar:{kind}", "calendar", "needs_attention", reason="signin_again")
    if card.get("health") == "attention":
        return item(f"calendar:{kind}", "calendar", "needs_attention", reason=CALENDAR_ERRORS.get(str(card.get("last_error_code")), "other"))
    return item(f"calendar:{kind}", "calendar", "connected")
