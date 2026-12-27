"""API-facing models of store visits, the opening hours and the slots (job AS, ADR 0067). The contract the web is built on: docs in the job AS report.

Every status and outcome is a closed word. Times are ISO instants (the screen shows them in Asia/Kolkata); `date` is the India calendar date of the start; a slot is named by its India clock time
"HH:MM". Money is integer paise. Nothing here carries a phone number, a key, a token or another business's data. Requests are closed: an unknown field is a 422."""

from __future__ import annotations

import datetime as dt
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator

Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
VisitStatus = Literal["booked", "confirmed", "arrived", "completed", "no_show", "cancelled"]
Outcome = Literal["bought", "will_return", "not_interested"]
Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
SlotStart = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Clock = Annotated[str, StringConstraints(pattern=r"^(([01][0-9]|2[0-3]):[0-5][0-9]|24:00)$")]
Purpose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# an advance is optional and never required; when asked for it is an amount in paise (at most 10 lakh rupees)
AdvancePaise = Annotated[int, Field(ge=1, le=100_000_000)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------------------------------------ hours
class DayHours(_Strict):
    """Opening and closing time of one weekday, "HH:MM" (closing up to "24:00": the last slot then ends at midnight). A closed day is `null` in the week."""

    open: SlotStart
    close: Clock

    @field_validator("close")
    @classmethod
    def _after_open(cls, close: str, info: object) -> str:
        opened = getattr(info, "data", {}).get("open")
        if opened is not None and not opened < close:
            raise ValueError("close must be after open")
        return close


class StoreSettingsIn(_Strict):
    """The whole week at once: every weekday is present, null = closed that day. `closed_dates` are single closed days (holidays)."""

    weekly_hours: dict[Weekday, DayHours | None]
    closed_dates: Annotated[list[dt.date], Field(max_length=200)] = []
    slot_minutes: Literal[15, 20, 30, 45, 60, 90, 120]
    # places per slot when the business has NO staff list; with staff, each active staff member is one place
    max_parallel: Annotated[int, Field(ge=1, le=50)]
    # a gap after every booking, for the same staff member and for the places count (0 = none)
    buffer_minutes: Annotated[int, Field(ge=0, le=60)] = 0

    @field_validator("weekly_hours")
    @classmethod
    def _all_seven(cls, week: dict[str, DayHours | None]) -> dict[str, DayHours | None]:
        if set(week) != set(WEEKDAYS):
            raise ValueError("every weekday must be present (null = closed)")
        return week


class StoreSettingsOut(_Strict):
    weekly_hours: dict[Weekday, DayHours | None]
    closed_dates: list[dt.date]
    slot_minutes: int
    max_parallel: int
    buffer_minutes: int = 0
    staff_count: int = 0
    # true while the business has never saved its own hours: these are the defaults (every day 10:00 to 20:30, 30-minute slots, 2 at once)
    is_default: bool


class StaffRefOut(_Strict):
    id: uuid.UUID
    name: str


class SlotOut(_Strict):
    start: str
    starts_at: datetime
    ends_at: datetime
    capacity: int
    free: int
    # the staff members free for this slot (empty when the business has no staff list); a booking names one of them or none ("any": the first free person is given)
    staff: list[StaffRefOut] = []
    # true when a connected calendar (Google) says the owner is busy then: the slot has no free place
    blocked: bool = False
    # an earlier slot of today: it can still be booked (a walk-in being written down) but it is behind us
    past: bool


class SlotsOut(_Strict):
    date: dt.date
    open: bool
    reason: Literal["closed_day", "closed_date", "past"] | None
    slot_minutes: int
    max_parallel: int
    buffer_minutes: int = 0
    staff_count: int = 0
    slots: list[SlotOut]


# ------------------------------------------------------------------------------------------------ visits
class BookVisitIn(_Strict):
    """Book a visit for a lead. The caller's `visit_id` makes a retry safe. There is NO field for a status, a contact, a source or an approver: the database decides them."""

    visit_id: uuid.UUID
    lead_id: uuid.UUID
    date: dt.date
    slot_start: SlotStart
    party_size: Annotated[int, Field(ge=1, le=50)] = 1
    purpose: Purpose | None = None
    note: Note | None = None
    # optional, off unless given: asking for an advance never blocks a visit
    advance_paise: AdvancePaise | None = None
    # optional: a staff member from GET /visits/staff; left out = the first free person is given (a business without staff has none)
    staff_id: uuid.UUID | None = None
    # the box "Send a WhatsApp confirmation" beside the booking (VISIT_CONFIRM_WHATSAPP; without that switch the field is refused): true or false for this visit, left out = the business's own setting
    send_confirmation: StrictBool | None = None


class VisitConfirmationOut(_Strict):
    """Will this customer get the WhatsApp confirmation? For the box beside a booking (ask with the lead or the call) and for a visit's page (ask with the visit)."""

    will_send: bool
    # null when it will go (or went); else one closed word the screen has a sentence for
    reason: Literal["off", "unticked", "not_connected", "automatic_sending_off", "no_mobile", "stopped", "not_customer", "not_confirmed", "no_permission", "other_number", "advance",
                    "first_message_not_approved", "too_late", "daily_limit", "failed", "held"] | None
    # the box's first state: the business's setting (for a visit: what was chosen)
    ticked: bool
    # now | morning (it is night in India and the customer has not written today) | done (handed over for sending) | null
    when: Literal["now", "morning", "done"] | None


class ChangeVisitIn(_Strict):
    """Move a visit that has not happened and/or change its details. Leave a field out to keep it. A visit that moves goes back to `booked` (the customer must confirm again).
    `date` and `slot_start` go together. `clear_advance` drops the advance; it cannot be combined with `advance_paise`."""

    date: dt.date | None = None
    slot_start: SlotStart | None = None
    party_size: Annotated[int, Field(ge=1, le=50)] | None = None
    purpose: Purpose | None = None
    note: Note | None = None
    advance_paise: AdvancePaise | None = None
    clear_advance: StrictBool = False
    # change who has the visit (the same time) or, with a new time, ask for that person; a moved visit keeps its person when they are free, else the first free one
    staff_id: uuid.UUID | None = None


class CancelVisitIn(_Strict):
    reason: Reason | None = None


class CompleteVisitIn(_Strict):
    """How the visit ended. `bought` may also start the order: give `order_id` (yours, so a retry makes one order) and, if the customer has more than one approved quote, `quote_id`.
    That uses the existing order flow: an APPROVED quote of this customer, an Owner or Admin with a second factor."""

    outcome: Outcome
    order_id: uuid.UUID | None = None
    quote_id: uuid.UUID | None = None


class SendMessageIn(_Strict):
    """Make a confirmation or a reminder of a visit in the customer's language. The words are fixed templates (the outbox policy decides what happens to them)."""

    kind: Literal["confirmation", "reminder"]
    language: Language = "en"


class OfferVisitIn(_Strict):
    language: Language = "en"


class VisitOut(_Strict):
    id: uuid.UUID
    lead_id: uuid.UUID
    contact_id: uuid.UUID | None
    # company name, the contact's short name ("Priya S.") and the city; null when there is none or the record was erased
    customer: str | None
    contact_name: str | None
    who: str
    city: str | None
    date: dt.date
    starts_at: datetime
    ends_at: datetime
    party_size: int
    purpose: str | None
    note: str | None
    status: VisitStatus
    source: Literal["staff", "assistant"]
    outcome: Outcome | None
    order_id: uuid.UUID | None
    advance_requested: bool
    advance_paise: int | None
    confirmation_message_id: uuid.UUID | None
    reminder_message_id: uuid.UUID | None
    # true once the message has really gone out through the channel
    confirmation_sent: bool
    reminder_sent: bool
    cancel_reason: str | None
    created_at: datetime
    confirmed_at: datetime | None
    arrived_at: datetime | None
    closed_at: datetime | None
    staff_id: uuid.UUID | None = None
    staff_name: str | None = None


class VisitResultOut(_Strict):
    visit: VisitOut
    replayed: bool = False


class VisitChangeOut(_Strict):
    visit: VisitOut
    moved: bool


class CallChangeOut(_Strict):
    """A visit that a caller wants to move or cancel (`open`), or that the assistant already changed on a call (`done`)."""

    id: uuid.UUID
    visit_id: uuid.UUID
    call_id: uuid.UUID
    lead_id: uuid.UUID
    customer: str | None
    wish: Literal["move", "cancel"]
    status: Literal["open", "done"]
    # false: the wish was not repeated and confirmed on the call; ask the customer first
    clear: bool
    from_at: dt.datetime
    # null: a cancel, or a move without an agreed time (pick one in the visit)
    to_at: dt.datetime | None
    created_at: dt.datetime


class CallChangeListOut(_Strict):
    items: list[CallChangeOut]


class CallChangeDecisionIn(_Strict):
    # accept: move or cancel the visit; decline: it stays; seen: take a done one off the list
    decision: Literal["accept", "decline", "seen"]


class CallChangeResultOut(_Strict):
    id: uuid.UUID
    status: Literal["accepted", "declined", "done"]
    replayed: bool
    visit: VisitOut


class VisitCompleteOut(_Strict):
    visit: VisitOut
    order_id: uuid.UUID | None
    replayed: bool


class VisitListOut(_Strict):
    # the India dates asked for (today when nothing was asked)
    from_: dt.date = Field(alias="from")
    to: dt.date
    items: list[VisitOut]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class TodayVisitOut(_Strict):
    """What the Today page needs for "At the store today": one line per visit that is still to come or here now."""

    id: uuid.UUID
    lead_id: uuid.UUID
    starts_at: datetime
    # short name: "Priya S."
    who: str
    # people with them: party_size - 1
    extra: int
    topic: str | None
    # confirmed | reminder_sent | requested (booked, the customer has not confirmed). A customer who is here now (`visit_status` arrived) shows as confirmed.
    status: Literal["confirmed", "reminder_sent", "requested"]
    visit_status: Literal["booked", "confirmed", "arrived"]


class TodayVisitsOut(_Strict):
    date: dt.date
    items: list[TodayVisitOut]


class MessageResultOut(_Strict):
    """The message the visit made in the outbox (read it there); `dispatched` is set when an Owner or Admin's action also handed due messages to the channel."""

    visit: VisitOut
    message: OutboxMessageOut
    replayed: bool
    dispatched: DispatchOut | None = None


class OfferVisitOut(_Strict):
    request: CallRequestOut
    message: OutboxMessageOut
    replayed: bool
    dispatched: DispatchOut | None = None


from app.outbox.models import CallRequestOut, DispatchOut, OutboxMessageOut  # noqa: E402

MessageResultOut.model_rebuild()
OfferVisitOut.model_rebuild()


# ------------------------------------------------------------------------------------------------ staff
class StaffIn(_Strict):
    """Create or change a staff member. The id is the caller's (so a retry changes nothing twice). `weekly_hours` null = the business's opening hours; a person who left is made `active: false`, never deleted."""

    name: Annotated[str, Field(min_length=1, max_length=60)]
    weekly_hours: dict[Weekday, DayHours | None] | None = None
    active: StrictBool = True

    @field_validator("weekly_hours")
    @classmethod
    def _all_seven(cls, week: dict[str, DayHours | None] | None) -> dict[str, DayHours | None] | None:
        if week is not None and set(week) != set(WEEKDAYS):
            raise ValueError("every weekday must be present (null = does not work that day)")
        return week


class StaffOut(_Strict):
    id: uuid.UUID
    name: str
    weekly_hours: dict[Weekday, DayHours | None] | None
    active: bool


class StaffListOut(_Strict):
    items: list[StaffOut]
