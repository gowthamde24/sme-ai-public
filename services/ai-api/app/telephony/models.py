"""The Calls page shapes (job phone-calls part 6). The contract for the web is docs/contracts/calls.md.

NOTE: no `from __future__ import annotations` (the models are attached to endpoint signatures at registration time)."""

# ruff: noqa: E501
import re
import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.talk_training.models import IntroduceAs
from app.visits.models import VisitOut

CallState = Literal["queued", "ringing", "in_progress", "completed", "no_answer", "busy", "voicemail", "failed", "refused", "cancelled"]


class CallBackOut(BaseModel):
    """The caller's number, kept only because a call raised a to-do somebody must call back (docs/contracts/caller-number.md). Owner, Admin and Sales only. Gone when the call is marked done, and after 14 days."""

    phone: str   # +digits
    on_do_not_call: bool   # the number is on the business's do-not-call list: they asked for THIS call back, and the assistant and campaigns still never dial it
    expires_at: datetime
    why: Literal["hung_up", "not_through"] | None = None   # null: the caller asked to be called back; else nobody could help them (HUNG_UP_CALL_BACK; kept 7 days instead of 14)


class VisitAskedOut(BaseModel):
    """The visit an incoming caller asked for (22 Dec 2026). Present only when the call asked for one (a clear time, a day or a time in their words, or the summary's "visit_booked").
    `at` comes ONLY from a clear time the caller agreed to (never guessed from the words); `bookable` says whether "Book this visit" (POST /calls/{id}/book-visit) can work, `reason` why not."""

    model_config = ConfigDict(extra="forbid")

    at: datetime | None = None
    day_text: str | None = None
    time_text: str | None = None
    bookable: bool = False
    reason: Literal["test_call", "no_number", "already_booked", "visit_cancelled", "do_not_call"] | None = None


class BookVisitFromCallIn(BaseModel):
    """"Book this visit": the India date and the slot's start, and a name for a caller who is not a contact yet (a found contact's saved name is never changed)."""

    model_config = ConfigDict(extra="forbid")

    date: date
    slot_start: Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    # the box "Send a WhatsApp confirmation" (VISIT_CONFIRM_WHATSAPP; refused without it): as in POST /visits
    send_confirmation: StrictBool | None = None


class BookVisitFromCallOut(BaseModel):
    visit: VisitOut   # the same shape as GET /visits items
    lead_id: str
    contact_id: str
    replayed: bool
    # true when the caller's number matched a contact the workspace already had; false when this press made the contact; null when the contact could not be read (22 Dec 2026)
    contact_existed: bool | None = None


class TurnOut(BaseModel):
    who: Literal["assistant", "caller"]
    text: str
    t: float | None = None
    # the line in English (owner, 7 Nov 2026): null when the line is English already or not translated yet; it may arrive a few seconds after the line
    text_en: str | None = Field(default=None, max_length=2000)


class CallOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    direction: Literal["outbound", "inbound"]
    state: CallState
    live: bool
    who: str                             # the contact's display name (name, else phone, else "Caller ending 998", else "New enquiry")
    can_take_over: bool = False          # true only when Take over works for THIS call: it is live, answered, on this server, and the person is an Owner or Admin
    assistant_name: str = "Priya"        # the assistant's name as it was on this call ("Priya" when the call has none noted)
    line: str | None = None              # the line the call came in on, by the name the operator gave it (Owner and Admin only; null for Sales)
    line_ending: str | None = None       # the last three digits of that line
    name: str | None = None              # only a REAL name (a contact's, or one the caller gave on the call): null otherwise, so a screen can say "What the caller wants"
    purpose: str | None
    language: str | None
    created_at: datetime
    answered_at: datetime | None
    ended_at: datetime | None
    elapsed_s: int | None                # live calls: seconds since the call was ANSWERED (0 while it rings); finished: its length
    duration_s: int | None
    outcome: str | None
    category: str | None
    summary_short: str | None
    refuse_reason: str | None
    lead_id: str | None
    task_id: str | None
    sandbox: bool
    simulated: bool
    ai_disclosed: bool
    recorded: bool                       # always false: no audio is kept
    cost_paise: int
    callback_at: datetime | None = None
    qualification: Literal["qualified", "rejected", "unclear"] | None = None   # the job's own rule applied by code to the call's answers (docs/contracts/qualification.md); null: the job has no rule or the call was not a conversation
    # for the Calls page (13 Nov 2026): a closed status and one plain sentence made only from closed words (never a name, a number or what was said)
    status: Literal["completed", "cut_short", "asked_person", "transferred", "no_answer", "rejected", "spam", "live"] = "completed"
    outcome_sentence: str = ""   # the English fallback; the web words it per language from `outcome_code`
    visit_asked: VisitAskedOut | None = None   # 22 Dec 2026: the visit the caller asked for, and whether a person can book it from the call
    test_call: bool = False      # audit 22 Dec (item 17): a test call (sandbox or simulated, as `from_test_call`), so a screen can mark it and leave it out of what it counts
    quick_hangup: bool = False   # audit 22 Dec (item 18): answered and over in under 5 seconds; its outcome_code is `quick_hangup` ("Hung up at once"). `status` is unchanged (it matches the database's counts)
    outcome_code: str = "finished"   # the closed word the sentence is made from (see call_words.all_codes): live, refused_<reason>, state_<state>, handover, category_<category>, outcome_<outcome>, finished


class CallsOut(BaseModel):
    items: list[CallOut]
    next_cursor: str | None
    updated_at: datetime
    poll_after_s: int = 5


class CorrectionOut(BaseModel):
    """"Correct it" (app v4): what a person fixed after the call. The AI's own summary and answers stay as they were."""

    model_config = ConfigDict(extra="forbid")

    summary: str | None = None
    captured: dict[str, str] | None = None
    note: str | None = None          # the person's note about how to talk / what the AI misunderstood: it goes into later calls' instructions
    corrected_at: datetime | None = None


class CorrectionIn(BaseModel):
    """Any of the three (at least one); an empty string or {} clears that field; a missing one keeps what is there."""

    model_config = ConfigDict(extra="forbid")

    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] | None = None
    captured: dict[Annotated[str, StringConstraints(min_length=1, max_length=40)], Annotated[str, StringConstraints(max_length=200)]] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class AnswerLabelledOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    text: str
    type: Literal["choice", "number", "yesno", "text"]
    value: str | int | float | bool
    unit: str | None = None


class RefusalCheckOut(BaseModel):
    """"Did they ask not to be called?" on a call where that is not sure (docs/contracts/refusal-to-check.md). `line`: which entry of `transcript` it is about, from 0. `holds_calls`: no automatic call goes to this number now."""

    state: Literal["open", "asked", "fine"]
    line: int | None = None
    holds_calls: bool = False
    calls_now: Literal["held", "listed", "free", "no_consent", "no_number"] = "held"   # may automatic calls go to them now? also after the answer
    people: list[str] = []   # the names of the saved people an answer is about: "asked" lists exactly these; empty: an unsaved caller
    can_answer: bool = False   # Owner and Admin: only they can read what was said
    answered_at: datetime | None = None


class RefusalAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: Literal["asked", "fine"]


class RefusalAnswerOut(BaseModel):
    call_id: str
    answer: Literal["asked", "fine"]
    answered_at: datetime
    on_do_not_call: bool | None   # is the number on the do-not-call list now? False with "asked": we have no number any more; null: a repeat
    calls_now: Literal["held", "listed", "free", "no_consent", "no_number"]   # with "asked": listed, or no_number (nothing was added). With "fine": free, no_consent (no permission to call them), held (another call of theirs has such a question), listed (they are on the list all the same)
    replayed: bool


class CallDetailOut(CallOut):
    contact_id: str | None = None   # the saved person of this call: their name is changed with PATCH /contacts/{id}; null: nobody is saved, the name is corrected on the call (POST /calls/{id}/correction)
    refusal_check: RefusalCheckOut | None = None   # null for nearly every call
    correction: CorrectionOut | None = None
    summary: str | None = None
    captured: dict[str, str] | None = None
    answers: dict[str, str | int | float | bool] | None = None   # the checked answers to the job's own questions, by question key (a word of the owner's list, a number, yes/no or a short phrase); null when the job asked none
    answers_labelled: list[AnswerLabelledOut] | None = None   # the same answers with the question words, type and unit as they were when the call ran (the owner may edit the questions later); null when the job asked none
    transcript: list[TurnOut] | None = None   # Owner and Admin only; Sales get null
    call_back: CallBackOut | None = None   # Owner, Admin, Sales; null when no number was kept (a call that raised no to-do, a hidden number, done, or older than 14 days)
    end_reason: str | None = None


class PlaceIn(BaseModel):
    """A test call from the business's Plivo line to a phone on the sandbox list."""

    model_config = ConfigDict(extra="forbid")

    to: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=20)] | None = None
    to_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=64)] | None = None   # an id from GET /calls/test-numbers, instead of a typed number
    language: Literal["en", "te", "hi", "kn", "ta", "ml", "mr"] = "en"
    goal: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=400)] | None = None   # what the call is for, in the owner's words (kept in memory until the callee answers; never in an address or a log)

    tone: Literal["respectful", "friendly", "casual"] | None = None   # the Owner's explicit choice of tone for THIS test call; it wins over the words of the goal. Absent: the goal's words decide ("casual", "friend", "respectful" ...), else friendly.
    employee_id: uuid.UUID | None = None   # (EMPLOYEES) the AI employee that makes this test call; none: the default one
    introduce_as: IntroduceAs | None = None   # the Owner's own choice for THIS test call ("Introduce as": business | owner | custom); never taken from the goal. Without it the workspace's saved setting applies.

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        """Exactly one of `to` (a typed number) and `to_id` (a listed one)."""
        if (self.to is None) == (self.to_id is None):
            raise ValueError("to")
        return self

    @field_validator("goal")
    @classmethod
    def _goal(cls, value: str | None) -> str | None:
        """No phone number, address or link in a goal (it is spoken to a person and read by a model): the person is already named by `to`."""
        if value is None:
            return None
        if re.search(r"\d{6,}", value.replace(" ", "").replace("-", "")) or "@" in value or re.search(r"https?://|www\.", value, re.I) or any(ord(c) < 32 for c in value):
            raise ValueError("goal")
        return " ".join(value.split())


class TestNumberOut(BaseModel):
    __test__ = False   # (not a pytest class)
    id: str
    masked: str
    label: str | None = None


class TestNumbersOut(BaseModel):
    __test__ = False
    items: list[TestNumberOut]
    default_introduce_as: IntroduceAs = IntroduceAs()   # what an Owner test call introduces itself as when the form chooses nothing: the saved setting, else the Owner's own name, else the business


class PlaceOut(BaseModel):
    call_id: str
    state: Literal["ringing"]


class SearchIn(BaseModel):
    """Search the words said on calls (docs/contracts/calls-search.md). A body, never a URL: what a person searches for is customer words."""

    model_config = ConfigDict(extra="forbid")
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    who: Literal["any", "caller"] = "any"
    direction: Literal["any", "inbound", "outbound"] = "any"
    limit: Annotated[int, Field(ge=1, le=25)] = 10
    offset: Annotated[int, Field(ge=0, le=500)] = 0


class SearchLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    i: int
    who: Literal["assistant", "caller"]
    t: float | None = None
    text: str
    text_en: str | None = None


class SearchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    call_id: uuid.UUID
    created_at: datetime
    direction: Literal["inbound", "outbound"]
    status: str
    language: str | None = None
    duration_s: int | None = None
    contact_id: uuid.UUID | None = None
    contact_name: str | None = None
    matches: list[SearchLine]
    more_matches: int


class SearchOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[SearchItem]
    has_more: bool
    limited: bool
    next_offset: int | None = None


class TextRetentionOut(BaseModel):
    """After how many days the words said on this business's calls are deleted (2 Dec 2026). `days` null = never (until the workspace is deleted): the default. Only the transcript goes; the call, its summary, the answers it captured, outcome, duration and cost stay."""

    model_config = ConfigDict(extra="forbid")
    days: Literal[30, 90, 180, 365] | None = None
    options: list[int] = [30, 90, 180, 365]
    updated_at: datetime | None = None


class TextRetentionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: Literal[30, 90, 180, 365] | None


class HandOverOut(BaseModel):
    """What happens when a caller asks for a person (26 Dec 2026). `enabled` false (the default): somebody calls back. True: the caller is connected to `phone` on these days (1 = Monday) between these minutes of the day in India;
    a to-do is kept either way. `available`: this deployment can connect calls (CALL_HAND_OVER)."""

    model_config = ConfigDict(extra="forbid")
    available: bool = False
    enabled: bool = False
    phone: str | None = None
    days: list[int] = [1, 2, 3, 4, 5, 6]
    from_minute: int = 600
    to_minute: int = 1140
    updated_at: datetime | None = None


class HandOverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool
    phone: Annotated[str, StringConstraints(max_length=20)] | None = None
    days: Annotated[list[Annotated[int, Field(strict=True, ge=1, le=7)]], Field(min_length=1, max_length=7)]
    from_minute: Annotated[int, Field(strict=True, ge=0, le=1439)]
    to_minute: Annotated[int, Field(strict=True, ge=1, le=1440)]


class ReturnCallOut(BaseModel):
    """May the assistant itself call a person back, once, who hung up or could not get through (HUNG_UP_AUTO_CALL)? `enabled` false is the default. `available`: this deployment can do it at all."""

    model_config = ConfigDict(extra="forbid")
    available: bool = False
    enabled: bool = False
    updated_at: datetime | None = None


class ReturnCallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


class CallerMemoryOut(BaseModel):
    """"Remember callers" (CALLER_MEMORY; docs/contracts/caller-memory.md). `available`: this deployment can do it at all; without it `enabled` is false. `updated_at` null: the shop never chose, `enabled` is the default."""

    model_config = ConfigDict(extra="forbid")
    available: bool = False
    enabled: bool = False
    updated_at: datetime | None = None


class CallerMemoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


class TakeOverSettingOut(BaseModel):
    """The business's switch for live take-over (job TO). `announces`: the deployment plays a short spoken announcement to the caller when a person takes over (a flag, off by default)."""

    enabled: bool
    updated_at: datetime | None = None
    announces: bool = False


class TakeOverSettingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool   # a real true or false: a safety switch is never turned on by "yes" or 1
