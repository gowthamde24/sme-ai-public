"""The task API shapes (job DR B1). Strict: an unknown field is a 422. The contract is packages/contracts/tasks.* and docs/contracts/tasks.md.

The PLAN is written by the API from the model's structured answer and checked here: closed words, bounded lengths, and a question key that is a plain identifier. Money is paise, computed by code from counts."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    field_validator,
    model_validator,
)

from app.crm.models import ApiUuid
from app.display_name import lead_title, without_display_name

Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
TemplateId = Literal["call_new_leads", "reengage_old_leads", "confirm_appointments", "collect_feedback", "payment_reminder", "supplier_price_enquiry", "offer_invite", "custom"]
Channel = Literal["call", "whatsapp", "both"]
Status = Literal["needs_answer", "planned", "approved", "running", "paused", "done", "cancelled"]
QuestionType = Literal["text", "amount", "date", "yesno"]
_KEY = re.compile(r"^[a-z][a-z0-9_]{1,30}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------------------------------------ requests
class ProvidedContact(_Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=32)]


class PlanIn(_Strict):
    task_id: ApiUuid | None = None
    instruction: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1500)]
    language: Language | None = None
    contacts: Annotated[list[ProvidedContact], Field(max_length=500)] | None = None


class AnswerIn(_Strict):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ExcludeIn(_Strict):
    contact_ids: Annotated[list[ApiUuid], Field(min_length=1, max_length=500)]
    excluded: bool = True


class ApproveIn(_Strict):
    plan_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    cap_paise: Annotated[int, Field(ge=0, le=10_000_000)] | None = None


class CapIn(_Strict):
    cap_paise: Annotated[int, Field(ge=0, le=10_000_000)]


# ------------------------------------------------------------------------------------------------ the plan (what the model may say; checked here)
class Question(_Strict):
    key: str
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    type: QuestionType = "text"

    @field_validator("key")
    @classmethod
    def _identifier(cls, value: str) -> str:
        if not _KEY.match(value):
            raise ValueError("a question key is a short lower-case identifier")
        return value


class Window(_Strict):
    date: str = "today"
    from_minute: Annotated[int, Field(ge=600, le=1260, multiple_of=15)] = 600
    to_minute: Annotated[int, Field(ge=600, le=1260, multiple_of=15)] = 1140

    @model_validator(mode="after")
    def _ordered(self) -> Window:
        if self.from_minute >= self.to_minute:
            raise ValueError("the window must start before it ends")
        if self.date not in ("today", "tomorrow"):
            try:
                date.fromisoformat(self.date)
            except ValueError:
                raise ValueError("the date is today, tomorrow or YYYY-MM-DD") from None
        return self


class FollowUp(_Strict):
    kind: Literal["none", "whatsapp_summary", "call_back"] = "none"
    after_hours: Annotated[int, Field(ge=1, le=168)] = 24


class Selector(_Strict):
    """Who, described: the API resolves it against the workspace's OWN contacts. The model never names an id."""

    segment: Literal["all_leads", "new_leads", "old_leads", "recent_leads", "provided_list"] | None = None
    days: Annotated[int, Field(ge=1, le=365)] | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)] | None = None

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data: Any) -> Any:
        """A model often sends the unused field as null or empty, or both fields: empty ones are dropped, and when both are given the name (the narrower one, fewer people) wins."""
        if not isinstance(data, dict):
            return data
        data = {k: v for k, v in data.items() if v not in (None, "", 0)}
        if "name" in data and "segment" in data:
            data = {k: v for k, v in data.items() if k not in ("segment", "days")}
        return data

    @model_validator(mode="after")
    def _one(self) -> Selector:
        if (self.segment is None) == (self.name is None):
            raise ValueError("a selector is a segment or a name")
        return self


class PlanDraft(_Strict):
    """The model's structured answer (tool `make_plan`)."""

    template: TemplateId = "custom"
    channel: Channel
    goal: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
    questions: Annotated[list[Question], Field(max_length=8)] = Field(default_factory=list)
    script_notes: Annotated[str, StringConstraints(max_length=800)] = ""
    message_text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)] | None = None
    window: Window = Field(default_factory=Window)
    follow_up: FollowUp = Field(default_factory=FollowUp)
    selectors: Annotated[list[Selector], Field(max_length=10)] = Field(default_factory=list)
    clarifying_question: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None

    @model_validator(mode="before")
    @classmethod
    def _drop_empty_selectors(cls, data: Any) -> Any:
        """A selector with nothing in it (the model's way of saying "everyone") is not one: dropped, and the default people apply."""
        if isinstance(data, dict) and isinstance(data.get("selectors"), list):
            kept = [s for s in data["selectors"] if not (isinstance(s, dict) and not any(v not in (None, "", 0) for v in s.values()))]
            data = {**data, "selectors": kept}
        return data

    @model_validator(mode="after")
    def _unique_keys(self) -> PlanDraft:
        keys = [q.key for q in self.questions]
        if len(keys) != len(set(keys)):
            raise ValueError("question keys are unique")
        return self


# ------------------------------------------------------------------------------------------------ responses
class SampleContact(_Strict):
    contact_id: uuid.UUID
    name: str | None

    @model_validator(mode="before")
    @classmethod
    def _ignore_display_name(cls, data: object) -> object:
        return without_display_name(data)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def display_name(self) -> str:
        return lead_title(self.name)


class Unmatched(_Strict):
    name: str | None
    phone_last4: str


class AudienceOut(_Strict):
    """WHICH group the plan is for (said on the card) and how many people that group has before anyone is skipped."""

    kind: Literal["new_enquiries", "all_leads", "recent_leads", "old_leads", "list", "one", "mixed"]
    count: int


class ConsentOut(_Strict):
    """How many of the group can be contacted (they gave their consent and are not stopped, erased or without a phone) and how many are skipped, by closed reason."""

    callable: int
    skipped: int
    reason_counts: dict[str, int] = Field(default_factory=dict)
    owner_named: bool = False   # the Owner named this ONE person themselves: their yes on the card is their consent (recorded when they approve)


class SkippedPerson(_Strict):
    name: str | None
    reason: str   # the closed word of the skip (erased, archived, suppressed, no_phone, opted_out, no_consent, no_proof_of_request, enquiry_too_old, weekly_limit, prospect_no_ai_call)


class PlanOut(_Strict):
    channel: Channel
    goal: str
    questions: list[Question]
    script_notes: str
    message_text: str | None
    window: Window
    follow_up: FollowUp
    contacts_total: int
    contacts_sample: list[SampleContact] = Field(default_factory=list)
    unmatched: list[Unmatched] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    note_codes: list[str] = Field(default_factory=list)   # the closed codes behind `notes` (the card says them in the conversation's language)
    audience: AudienceOut | None = None
    consent: ConsentOut | None = None
    person_notes: str | None = None                       # the owner's note about the ONE person (context for the call; never read out)
    skipped_sample: list[SkippedPerson] = Field(default_factory=list)   # at most ten of the people who are left out, while the plan waits for the Owner
    calls_available: bool | None = None                   # can an approved call list of this workspace dial now? None: not a call plan, or not asked (the list of tasks, a plan already approved)
    calls_blocked_reason: str | None = None               # calling_not_on | telephony_off | outbound_paused_by_staff | no_own_number | usage_not_accepted | billing_blocked | complaints_pause | school_rule
    needs_second_confirm: bool = False                    # more than 50 people: a yes needs a second yes (POST confirm with second_confirm true)


class Estimate(_Strict):
    contacts: int
    calls: int
    messages: int
    minutes: int
    cost_paise: int
    basis: str


class Progress(_Strict):
    total: int
    excluded: int
    waiting: int
    in_progress: int
    done: int
    failed: int
    skipped: int
    reached: int
    positive: int


class TaskOut(_Strict):
    id: uuid.UUID
    status: Status
    instruction: str
    language: Language
    template: TemplateId
    question: str | None
    plan: PlanOut | None
    estimate: Estimate | None
    cap_paise: int | None
    spent_paise: int
    pause_reason: Literal["cap", "owner", "daily_limit", "staff"] | None
    progress: Progress
    origin: Literal["screen", "conversation"] = "screen"   # where it was made: a plan proposed in a conversation never waits in Needs you
    employee_id: uuid.UUID | None = None   # the AI employee that has this task now (null: the default employee); change it with POST /employees/assign
    plan_sha256: str | None
    simulated: bool = True
    wording: Literal["draft"] = "draft"
    created_at: str
    approved_at: str | None
    finished_at: str | None


class TaskContactOut(_Strict):
    id: uuid.UUID
    contact_id: uuid.UUID
    lead_id: uuid.UUID | None = None
    name: str
    phone_last4: str | None
    status: Literal["waiting", "excluded", "in_progress", "done", "failed", "skipped"]
    skip_reason: str | None
    outcome: str | None
    outcome_category: str | None
    captured: dict[str, Any] | None
    summary: str | None = None
    simulated: bool = True

    @model_validator(mode="before")
    @classmethod
    def _ignore_display_name(cls, data: object) -> object:
        return without_display_name(data)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def display_name(self) -> str:
        return lead_title(self.name, None, self.phone_last4)


class AskFirstItemOut(_Strict):
    """A plan left out people whose consent is not known: `people` still need to agree first (`asked` of them were sent a WhatsApp ask). Needs you shows it as "12 people need to agree first"."""

    task_id: uuid.UUID
    goal: str | None
    channel: Channel | None
    status: str
    created_at: datetime
    people: int
    asked: int


class AskFirstOut(_Strict):
    items: list[AskFirstItemOut]


class CallLimitOut(_Strict):
    """The business's own per-day call limit (default 100) and today's use."""

    limit: int
    used: int
    remaining: int
    default_limit: int = 100


class CallLimitIn(_Strict):
    limit: Annotated[int, Field(ge=1, le=5000, strict=True)]


class TaskContactsOut(_Strict):
    contacts: list[TaskContactOut]
    next_cursor: str | None


class TemplateOut(_Strict):
    id: str
    label: str
    channel_default: Channel
    needs_pack: str | None
    promotional: bool
    example_instruction: str


class TemplatesOut(_Strict):
    templates: list[TemplateOut]


class TranscriptLine(_Strict):
    who: Literal["assistant", "contact"]
    text: str


class ReportRow(_Strict):
    contact_id: uuid.UUID
    name: str
    phone_last4: str | None
    outcome: str
    category: str | None
    captured: dict[str, Any] | None
    summary: str | None = None
    transcript: list[TranscriptLine] | None
    recording_url: str | None = None
    simulated: bool = True
    message_status: str | None   # what the outbox says NOW (migration 20261231998807), not at the moment it was handed over
    message_reason: str | None = None   # the closed word why it did not go (app/whatsapp/not_sent.py)

    @model_validator(mode="before")
    @classmethod
    def _ignore_display_name(cls, data: object) -> object:
        return without_display_name(data)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def display_name(self) -> str:
        return lead_title(self.name, None, self.phone_last4)


class ReportTotals(_Strict):
    contacts: int
    reached: int
    positive: int
    negative: int
    unclear: int
    no_answer: int
    spent_paise: int


class ReportOut(_Strict):
    task_id: uuid.UUID
    status: Status
    short_answer: str
    short_answer_kind: Literal["cheapest", "counts"]
    totals: ReportTotals
    rows: list[ReportRow]
    simulated: bool = True
    wording: Literal["draft"] = "draft"
