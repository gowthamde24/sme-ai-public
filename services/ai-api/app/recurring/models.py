"""The shapes of the recurring reminders API (docs/contracts/recurring-reminders.md). Requests are strict (no unknown field); answers are closed. No phone number and no customer's message is in any answer."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Channel = Literal["whatsapp", "call"]
Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
Unit = Literal["week", "month", "year"]
Status = Literal["active", "paused", "deleted"]
Action = Literal["pause", "resume", "delete"]
Time = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Reference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9/._ -]{0,39}$")]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RepeatIn(_In):
    unit: Unit
    every: int = Field(ge=1, le=24)
    anchor_date: date   # the first due date; a month or a year keeps its day of the month (31 = the last day of a short month)


class StepIn(_In):
    offset_days: int = Field(ge=-60, le=30)   # days from the due date (negative = before)
    time: Time   # India time, outside the quiet hours for a WhatsApp reminder


class ContactIn(_In):
    contact_id: uuid.UUID
    reference: Reference | None = None   # fills {{reference}} for this customer (a flat, a class, a plan)


class ReminderIn(_In):
    id: uuid.UUID | None = None   # the caller's own id makes a retry safe: the same id and the same words give the same reminder back
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    channel: Channel
    language: Language
    wa_template_id: uuid.UUID | None = None   # required for whatsapp (an approved template of purpose reminder in `language`), ignored for call
    message_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=600)]   # merge fields: {{name}} {{due_date}} {{reference}} {{business}}; no amount, money word or link
    repeat: RepeatIn
    steps: list[StepIn] = Field(min_length=1, max_length=3)   # a call task has exactly one
    contacts: list[ContactIn] = Field(min_length=1, max_length=500)


class RepeatOut(_Out):
    unit: Unit
    every: int
    anchor_date: date


class ReminderOut(_Out):
    id: uuid.UUID
    name: str
    channel: Channel
    language: Language
    wa_template_id: uuid.UUID | None
    message_text: str
    repeat: RepeatOut
    steps: list[dict[str, int | str]]
    status: Status
    contacts_count: int
    next_due: date | None   # the next due date not yet made into a campaign; null once deleted
    last_due_date: date | None
    occurrences: int   # how many due dates have been made into campaigns
    last_campaign_id: uuid.UUID | None   # the campaign of the last due date (read it with the campaigns routes)
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    paused_at: datetime | None
    deleted_at: datetime | None


class ContactOut(_Out):
    contact_id: uuid.UUID
    reference: str | None
    name: str | None   # null for a customer who was erased


class ReminderDetailOut(ReminderOut):
    upcoming: list[date]   # the next three due dates
    contacts: list[ContactOut]


class ReminderSavedOut(_Out):
    reminder: ReminderOut
    created: bool


class ReminderListOut(_Out):
    items: list[ReminderOut]
    next_cursor: str | None


class ReminderStateOut(_Out):
    reminder: ReminderOut
    campaigns_moved: int   # how many open campaigns of earlier due dates were paused, resumed or cancelled with it
