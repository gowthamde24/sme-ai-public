"""The owner's morning page in one read (docs/contracts/today-morning.md): the database's numbers, timeline and set-up facts (`public.today_morning`), the Needs-you list Today already shows, and each helper's
line from the AI team's day, shaped into closed words and numbers a screen can word in its own language. Pure: no I/O. Nothing here is made up: a value the data does not have is `null` or absent."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.today.models import NeedsYouItem, TodayOut

MAX_NEEDS = 5
NUMBER_KEYS = ("calls_answered", "calls_missed", "new_enquiries", "visits_booked", "whatsapp_sent")

# what a Needs-you item of this kind means for the heads-up strip (a closed word and the item's own target for the button)
HEADS_UP_OF = {
    "topup_low": "credits_low", "topup_empty": "credits_low", "credits_low": "credits_low", "line_renewal": "credits_low",
    "reply_free_used_add_credits": "credits_low", "reply_credits_low": "credits_low", "reply_credits_empty": "credits_low",   # they stand in the place of the credits_low card (998875)
    "crm_push_failing": "tool_disconnected", "indiamart_key_expired": "tool_disconnected",
    "message_needs_change": "template_needs_change",
}


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Blocker(_Out):
    key: Literal["no_team_member", "team_paused", "needs_phone_number", "whatsapp_not_connected", "sending_stopped"]
    ref: str | None   # the screen that fixes it (a closed word the web maps to its own page), null when only Stack19 can


class Status(_Out):
    state: Literal["on", "paused", "setup"]
    needs_you: int
    blockers: list[Blocker]   # always present; the web shows them as buttons when the state is paused or setup


class NeedsYouBlock(_Out):
    total: int
    items: list[NeedsYouItem]   # at most five, in the order Today gives them (most urgent first)


class Pair(_Out):
    today: int
    yesterday: int


class Numbers(_Out):
    calls_answered: Pair
    calls_missed: Pair
    new_enquiries: Pair
    visits_booked: Pair
    whatsapp_sent: Pair
    whatsapp_waiting: int   # right now, waiting for the owner's approval


class ComingUp(_Out):
    at: datetime
    kind: Literal["visit", "callback", "followup"]
    who: str | None   # the contact's name as stored
    ref: dict[str, str | None]   # {type: lead|call, id}


class TeamLine(_Out):
    helper: str
    state: Literal["busy", "due", "waiting", "idle"] | None
    did_today: int
    next_run_at: str | None


class HeadsUp(_Out):
    kind: Literal["credits_low", "tool_disconnected", "template_needs_change", "quiet_hours"]
    target_type: str | None
    target_id: str | None


class Step(_Out):
    key: Literal["connect_tools", "add_member", "add_products", "test_call", "opening_hours", "handover_rules"]
    done: bool


class GetStarted(_Out):
    steps: list[Step]


class Credits(_Out):
    balance: int


class MorningOut(_Out):
    date: str
    business_name: str
    status: Status
    needs_you: NeedsYouBlock
    numbers: Numbers
    coming_up: list[ComingUp]
    team: list[TeamLine]
    heads_up: list[HeadsUp]
    get_started: GetStarted | None   # null once every step is done
    credits: Credits | None   # null until the credits wallet is live


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def status_of(facts: dict[str, Any], needs_total: int) -> Status:
    total, on = _int(facts.get("members_total")), _int(facts.get("members_on"))
    blockers: list[Blocker] = []
    if total == 0:
        blockers.append(Blocker(key="no_team_member", ref="ai_team"))
    elif on == 0:
        blockers.append(Blocker(key="team_paused", ref="ai_team"))
    if not facts.get("has_phone_number"):
        blockers.append(Blocker(key="needs_phone_number", ref="phone_numbers"))
    if not facts.get("whatsapp_connected"):
        blockers.append(Blocker(key="whatsapp_not_connected", ref="whatsapp"))
    elif not facts.get("sending_on"):
        blockers.append(Blocker(key="sending_stopped", ref=None))
    state: Literal["on", "paused", "setup"] = "setup" if total == 0 else ("paused" if on == 0 else "on")
    return Status(state=state, needs_you=needs_total, blockers=blockers)


def heads_up_of(needs: list[NeedsYouItem], facts: dict[str, Any]) -> list[HeadsUp]:
    out: list[HeadsUp] = []
    seen: set[str] = set()
    for item in needs:
        kind = HEADS_UP_OF.get(item.kind)
        if kind and kind not in seen:
            seen.add(kind)
            out.append(HeadsUp(kind=kind, target_type=item.target.type, target_id=str(item.target.id)))   # type: ignore[arg-type]
    if facts.get("quiet_now"):
        out.append(HeadsUp(kind="quiet_hours", target_type=None, target_id=None))
    return out


def get_started_of(facts: dict[str, Any], extras: dict[str, bool | None] | None = None) -> GetStarted | None:
    """The first steps. `extras` are two steps read from other settings (`opening_hours`: the shop's hours were saved; `handover_rules`: at least one hand-over person is set); a step whose answer is None (unreadable) is left out, never guessed."""
    steps = [
        Step(key="connect_tools", done=bool(facts.get("has_connections") or facts.get("whatsapp_connected"))),
        Step(key="add_member", done=_int(facts.get("members_total")) > 0),
        Step(key="add_products", done=bool(facts.get("has_products"))),
        Step(key="test_call", done=bool(facts.get("has_test_call"))),
        *(Step(key=key, done=value) for key, value in (extras or {}).items() if value is not None and key in ("opening_hours", "handover_rules")),  # type: ignore[arg-type]
    ]
    return None if all(s.done for s in steps) else GetStarted(steps=steps)


def team_of(lanes: list[dict[str, Any]] | None) -> list[TeamLine]:
    out: list[TeamLine] = []
    for lane in lanes or []:
        status = lane.get("status_now") or {}
        out.append(TeamLine(helper=str(lane["helper"]), state=status.get("kind"), did_today=_int(lane.get("count_today")), next_run_at=lane.get("next_run_at")))
    return out


def shape_morning(raw: Any, today: TodayOut, lanes: list[dict[str, Any]] | None, business_name: str, credits: int | None = None, extras: dict[str, bool | None] | None = None) -> MorningOut:
    if not isinstance(raw, dict):
        raise ValueError("morning")
    facts: dict[str, Any] = raw["facts"] if isinstance(raw.get("facts"), dict) else {}
    numbers: dict[str, Any] = raw["numbers"] if isinstance(raw.get("numbers"), dict) else {}
    now_day, before = numbers.get("today") or {}, numbers.get("yesterday") or {}
    pairs = {k: Pair(today=_int(now_day.get(k)), yesterday=_int(before.get(k))) for k in NUMBER_KEYS}
    coming = [ComingUp(at=c["at"], kind=c["kind"], who=c.get("who") or None, ref={"type": (c.get("ref") or {}).get("type"), "id": (c.get("ref") or {}).get("id")}) for c in raw.get("coming_up") or []]
    return MorningOut(
        date=str(raw["date"]),
        business_name=business_name,
        status=status_of(facts, len(today.needs_you)),
        needs_you=NeedsYouBlock(total=len(today.needs_you), items=today.needs_you[:MAX_NEEDS]),
        numbers=Numbers(**pairs, whatsapp_waiting=_int(raw.get("whatsapp_waiting"))),
        coming_up=coming,
        team=team_of(lanes),
        heads_up=heads_up_of(today.needs_you, facts),
        get_started=get_started_of(facts, extras),
        credits=Credits(balance=credits) if credits is not None else None,
    )
