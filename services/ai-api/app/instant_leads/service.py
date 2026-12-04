"""Shaping: the tabs' connection words (from the Lead sources cards), the page cursor, and whether
this system calls new leads at all. Pure except for the repository and the cards it is given."""

from __future__ import annotations

import base64
import binascii
import uuid
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any, Literal, get_args

from app.errors import ApiError
from app.instant_leads.models import SourceKey, SourceState

SOURCES: tuple[str, ...] = tuple(get_args(SourceKey))
# the Lead sources cards that stand for each tab (app/lead_sources/cards.py)
CARDS: dict[str, tuple[str, ...]] = {
    "meta_ads": ("meta", "click_to_whatsapp"),
    "instagram_dm": (),
    "whatsapp": ("whatsapp",),
    "website": ("website",),
    "google_sheets": ("sheets",),
    "portals": ("indiamart", "email_forward"),
    "other": ("missed_calls", "google_ads"),
}
_WORD: dict[str, SourceState] = {
    "connected": "connected",
    "needs_attention": "needs_attention",
    "not_connected": "not_connected",
    "coming_soon": "not_available",
}
_BEST: tuple[SourceState, ...] = ("needs_attention", "connected", "not_connected", "not_available")
CallingMode = Literal["off", "test"]


def best_state(states: Iterable[SourceState]) -> SourceState:
    found = set(states)
    return next((s for s in _BEST if s in found), "not_available")


def states(cards: list[dict[str, Any]] | None, totals: dict[str, int]) -> dict[str, SourceState]:
    """Each tab's word. Without the cards (a role that may not read them) a tab that has received
    something is connected and the rest are not."""
    by_card = {str(c.get("kind")): _WORD.get(str(c.get("status"))) for c in cards or []}
    out: dict[str, SourceState] = {}
    for key, kinds in CARDS.items():
        if not kinds:
            out[key] = "not_available"
        elif cards is None:
            out[key] = "connected" if totals.get(key) else "not_connected"
        else:
            out[key] = best_state(w for k in kinds if (w := by_card.get(k)) is not None)
    out["all"] = best_state(out.values())
    return out


def summary(raw: dict[str, Any], cards: list[dict[str, Any]] | None,
            mode: CallingMode) -> dict[str, Any]:
    counted = {str(k): v for k, v in (raw.get("sources") or {}).items()}
    totals = {k: int(v.get("count_total") or 0) for k, v in counted.items()}
    words = states(cards, totals)
    pending = {str(k): max(0, int(v or 0)) for k, v in (raw.get("pending") or {}).items()}
    rows = []
    for key in SOURCES:
        picked = list(counted.values()) if key == "all" else [counted.get(key) or {}]
        lasts = [str(v["last_at"]) for v in picked if v.get("last_at")]
        rows.append({
            "key": key, "state": words[key],
            "count_7d": sum(int(v.get("count_7d") or 0) for v in picked),
            "count_total": sum(int(v.get("count_total") or 0) for v in picked),
            "last_at": max(lasts, key=datetime.fromisoformat) if lasts else None,
            "pending_count": sum(pending.values()) if key == "all" else pending.get(key, 0),
        })
    return {"sources": rows, "queue": raw.get("queue"),
            "calling": {"mode": mode, "rule_on": bool(raw.get("rule_on"))}}


def cursor_of(at: str, row_id: str) -> str:
    return base64.urlsafe_b64encode(f"{at}|{row_id}".encode()).decode().rstrip("=")


def read_cursor(cursor: str | None) -> tuple[str, str] | None:
    if not cursor:
        return None
    try:
        text = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, row_id = text.split("|", 1)
        datetime.fromisoformat(at)
        uuid.UUID(row_id)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise ApiError(422, "validation_error", "Invalid input: cursor",
                       extra={"fields": ["cursor"]}) from None
    return at, row_id


def page(rows: list[Any], limit: int, at_key: str,
         shape: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """The database gives one row more than asked when there is a next page."""
    kept = rows[:limit]
    more = len(rows) > limit and bool(kept)
    nxt = cursor_of(str(kept[-1][at_key]), str(kept[-1]["id"])) if more else None
    return {"items": [shape(dict(r)) for r in kept], "next_cursor": nxt}


def queue_item(row: dict[str, Any], mode: CallingMode) -> dict[str, Any]:
    row.pop("id", None)
    row["group"] = "needs_retry" if int(row.get("attempts") or 0) > 0 else "waiting_first_call"
    if mode == "off":
        row["held"] = "calling_off"
    return row
