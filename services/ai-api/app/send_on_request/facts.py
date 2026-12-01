"""Gathering the facts the gate looks at (send-on-request, step 2). The ONLY code of the feature that reads state, behind a small interface (`Sources`) so that tests use fakes and the real one (database
functions, to be written with the migration) plugs in later. A source that fails or answers something unusable leaves its fact at the NOT-allowed value: the gate then sends nothing. No customer words are kept here."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Protocol, TypeVar

from app.send_on_request.gate import DEFAULT_DAILY_LIMIT, Facts, Kind
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.send_on_request.facts")
_T = TypeVar("_T")


@dataclass(frozen=True)
class WorkspaceSettings:
    switches: dict[str, bool]   # kind -> on
    daily_limit: int = DEFAULT_DAILY_LIMIT
    sending_connected: bool = False


@dataclass(frozen=True)
class ConversationState:
    stopped: bool = True
    has_permission: bool = False
    window_open: bool = False
    template_approved: bool = False


@dataclass(frozen=True)
class Found:
    """What exists for what was asked: how many (photos, items, bookings, quote lines), whether it is the asker's own (a booking), whether a quote is wholly from saved prices."""

    count: int = 0
    is_theirs: bool = False
    wholly_from_saved_prices: bool = False


class Sources(Protocol):
    def settings(self, tenant: uuid.UUID) -> WorkspaceSettings: ...
    def conversation(self, tenant: uuid.UUID, lead: uuid.UUID) -> ConversationState: ...
    def sent_today(self, tenant: uuid.UUID, lead: uuid.UUID) -> int: ...
    def found(self, tenant: uuid.UUID, lead: uuid.UUID, kind: Kind, text: str) -> Found: ...


def _read(name: str, read: object, default: _T) -> _T:
    """One read; any failure or a wrong type gives the not-allowed default (a log line with the name only)."""
    try:
        got = read()  # type: ignore[operator]
    except TokenRejected:
        raise   # a refused token is the worker's to see, never a "not allowed" fact
    except Exception as exc:  # noqa: BLE001 - a failing read must never become a send
        logger.warning("send_on_request: could not read %s (%s)", name, exc.__class__.__name__)
        return default
    return got if isinstance(got, type(default)) else default


def facts_for(sources: Sources, tenant: uuid.UUID, lead: uuid.UUID, kind: Kind, text: str, *, employee_may_send_media: bool = True) -> Facts:
    settings = _read("settings", lambda: sources.settings(tenant), WorkspaceSettings(switches={}))
    state = _read("conversation", lambda: sources.conversation(tenant, lead), ConversationState())
    sent = _read("sent_today", lambda: sources.sent_today(tenant, lead), 10**6)   # unknown count = over any limit
    found = _read("found", lambda: sources.found(tenant, lead, kind, text), Found())
    return Facts(
        kind=kind,
        text=text,
        sending_connected=bool(settings.sending_connected),
        switch_on=settings.switches.get(kind) is True,
        employee_may_send_media=employee_may_send_media,
        stopped=state.stopped,
        has_permission=state.has_permission,
        items_found=max(0, found.count),
        booking_is_theirs=found.is_theirs if kind == "booking_details" else True,
        quote_wholly_from_saved_prices=found.wholly_from_saved_prices if kind == "quote" else False,
        sent_today_to_them=max(0, sent),
        daily_limit=settings.daily_limit,
        window_open=state.window_open,
        template_approved=state.template_approved,
    )
