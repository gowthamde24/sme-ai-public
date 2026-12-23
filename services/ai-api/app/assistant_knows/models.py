# ruff: noqa: E501
"""The answer of GET /v1/tenants/{tenant_id}/ai-assistant/knows (agreed with the planner and the web, 22 Dec 2026). Closed models; always the same 7 keys in the same order (app.assistant_knows.service.KEYS).
`data` is the structured twin of `summary` (null when there is nothing structured), so the web can say it in Telugu, Hindi or Kannada; it never carries an address text, a link or an exact amount."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Key = Literal["name_town", "address_map", "hours", "sells", "prices", "never_promise", "call_back"]
Reason = Literal["refused", "unavailable"]
SUMMARY_MAX = 80
Summary = Annotated[str, StringConstraints(max_length=SUMMARY_MAX)]
Clock = Annotated[str, StringConstraints(pattern=r"^\d{2}:\d{2}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NameTownData(_Strict):
    name: str
    town: str | None   # null: the name is known, the town is not (the item is then known=false, with this data and no summary)


class AddressMapData(_Strict):
    address_set: bool
    map_set: bool


class DaysHoursData(_Strict):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    days: list[Annotated[int, Field(ge=1, le=7)]]   # 1 = Monday ... 7 = Sunday
    from_: Clock = Field(alias="from")
    to: Clock


class DayHours(_Strict):
    open: Clock
    close: Clock


class WeeklyHoursData(_Strict):
    """The shop's own per-day hours (store_settings.weekly_hours, carried in the pack since migration 20261231998650): null = closed that day."""

    mon: DayHours | None
    tue: DayHours | None
    wed: DayHours | None
    thu: DayHours | None
    fri: DayHours | None
    sat: DayHours | None
    sun: DayHours | None


class CountData(_Strict):
    count: int


class RangeData(_Strict):
    from_rupees: int | float
    up_to_rupees: int | float


class CallBackData(_Strict):
    name: str | None = None   # the typed name, only when choice is "name"; null for "owner" / "team" (the te/hi/kn screens word those from `choice`, never from an English word)
    choice: Literal["team", "owner", "name"] = "team"   # 22 Dec 2026 (owner): the choice itself, so the web words it in its own language
    saved: bool = False   # somebody chose it; False = the business type's default


ItemData = NameTownData | AddressMapData | WeeklyHoursData | DaysHoursData | RangeData | CountData | CallBackData


class KnowsItem(_Strict):
    key: Key
    known: bool
    summary: Summary | None   # short words for the screen; never an amount (except a price RANGE under "prices"), never a link, never anything about a customer
    data: ItemData | None = None


class KnowsOut(_Strict):
    available: bool           # false: the call's fact pack could not be read (items empty); never a guess
    reason: Reason | None     # "refused" (the database said no, e.g. before the Owner/Admin door is live) or "unavailable"; null when available
    items: list[KnowsItem]
    notes_fit: bool           # every line of the owner's notes made it into the call's pack (true when there are no notes); false when not available
    setup_draft: bool = True  # always true in this API version: POST /ai-assistant/setup/draft ("talk once, confirm") is there, for the same Owner/Admin roles as this route; older screens ignore the key
