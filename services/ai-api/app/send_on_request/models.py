"""The shapes of send-on-request (docs/contracts/send-on-request.md). No `from __future__ import annotations`: request models are attached to the endpoint signatures at registration time."""

# ruff: noqa: E501

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

KindWord = Literal["photos", "catalogue", "booking_details", "quote"]
OutcomeWord = Literal["sent", "queued", "waiting_for_window", "asked_you", "not_sent"]
ReasonWord = Literal["money", "no_permission", "window_closed", "stopped", "daily_limit", "nothing_to_send", "not_their_booking", "quote_needs_you", "not_connected", "type_off"]


class TypeOn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool


class TypeOnPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: StrictBool


class TypesOut(BaseModel):
    photos: TypeOn
    catalogue: TypeOn
    booking_details: TypeOn
    quote: TypeOn


class SendingOut(BaseModel):
    connected: bool
    reason: Literal["whatsapp_not_connected", "sending_off"] | None = None


class OnCallOut(BaseModel):
    """What happens when a caller asks for photos on a call, and why photos could not go now (null: they can)."""

    samples: Literal["todo", "whatsapp"]
    blocked_by: Literal["whatsapp_not_connected", "automatic_sending_off", "first_message_not_approved"] | None = None


class OnCallPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    samples: Literal["todo", "whatsapp"]


class SettingsOut(BaseModel):
    types: TypesOut
    daily_limit_per_customer: int
    sending: SendingOut
    on_call: OnCallOut | None = None   # null while CALL_SAMPLES is off


class TypesPatch(BaseModel):
    """Only the four types the contract names; money is never a type (extra keys are refused)."""

    model_config = ConfigDict(extra="forbid")
    photos: TypeOnPatch | None = None
    catalogue: TypeOnPatch | None = None
    booking_details: TypeOnPatch | None = None
    quote: TypeOnPatch | None = None


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    types: TypesPatch | None = None
    daily_limit_per_customer: Annotated[StrictInt, Field(ge=1, le=20)] | None = None
    on_call: OnCallPatch | None = None


class LogItemOut(BaseModel):
    id: str
    at: str
    lead_id: str
    name: str | None = None
    type: KindWord
    what: list[str]
    outcome: OutcomeWord
    reason: ReasonWord | None = None


class LogOut(BaseModel):
    items: list[LogItemOut]
    next_cursor: str | None = None
