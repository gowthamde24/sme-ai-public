"""The shapes of /instant-leads (docs/contracts/instant-leads.md). No phone number and no e-mail
in any of them."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

SourceKey = Literal[
    "all", "meta_ads", "instagram_dm", "whatsapp", "website", "google_sheets", "portals", "other"
]
SourceState = Literal["connected", "needs_attention", "not_connected", "not_available"]
CallState = Literal["not_planned", "waiting", "retry", "called", "stopped"]
CallResult = Literal["connected", "no_answer", "busy", "voicemail", "failed"]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceOut(_Out):
    key: SourceKey
    state: SourceState
    count_7d: int
    count_total: int
    last_at: datetime | None
    pending_count: int = 0   # Facebook leads still being read; meta_ads and all only


class QueueCounts(_Out):
    waiting_first_call: int
    needs_retry: int


class Calling(_Out):
    mode: Literal["off", "test"]
    rule_on: bool


class SummaryOut(_Out):
    sources: list[SourceOut]
    queue: QueueCounts
    calling: Calling


class CallOut(_Out):
    state: CallState
    at: datetime | None
    result: CallResult | None
    reason: str | None


class ActivityItem(_Out):
    id: uuid.UUID
    lead_id: uuid.UUID
    name: str | None
    source: SourceKey
    source_tag: str
    kind: Literal["first", "repeat"]
    received_at: datetime
    message: str | None
    call: CallOut


class ActivityOut(_Out):
    items: list[ActivityItem]
    next_cursor: str | None


class QueueItem(_Out):
    lead_id: uuid.UUID
    name: str | None
    source: SourceKey
    received_at: datetime
    group: Literal["waiting_first_call", "needs_retry"]
    due_at: datetime
    attempts: int
    last_result: CallResult | None
    held: Literal["calling_off", "outside_hours", "no_minutes", "rule_paused"] | None


class QueueOut(_Out):
    items: list[QueueItem]
    next_cursor: str | None
