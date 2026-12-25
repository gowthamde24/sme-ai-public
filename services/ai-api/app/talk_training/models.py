"""The Owner's training of how the assistant talks on calls. Every text is the Owner's own words; an answer, a greeting or an example never states an amount, a percentage or a promise (the same rule as
the lead playbook); the never-say list is enforced by code on every spoken line (app/talk_training/guard.py)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.leadspack.models import PRICE_OR_PROMISE
from app.opening.render import braces_ok
from app.talk_training import follow_up as follow_up_mod
from app.talk_training import introduce

Address = Literal["plain", "sir_madam", "garu", "ji"]
Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Ask = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Said = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=240)]


def _no_price_or_promise(value: str) -> str:
    if PRICE_OR_PROMISE.search(value):
        raise ValueError("price_or_promise")
    return value


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Objection(_Strict):
    hears: Said
    answer: Answer

    @field_validator("answer")
    @classmethod
    def _answer(cls, value: str) -> str:
        return _no_price_or_promise(value)


class Example(_Strict):
    customer: Said
    answer: Answer

    @field_validator("answer")
    @classmethod
    def _answer(cls, value: str) -> str:
        return _no_price_or_promise(value)


class SayLike(_Strict):
    """"Say it like this" (owner, 6 Nov 2026, app v4): the business's own way of saying something, and optionally what to say it INSTEAD of ("pattu cheera" instead of "silk saree")."""

    say: Short
    instead_of: Short | None = None

    @field_validator("say")
    @classmethod
    def _say(cls, value: str) -> str:
        return _no_price_or_promise(value)


class IntroduceAs(_Strict):
    """"Introduce as" (owner, 11 Nov 2026): business name (default), the owner's name, or the Owner's own words. Always says "AI assistant"; no digit, link, or "human/person" words (app/talk_training/introduce.py)."""

    kind: Literal["business", "owner", "custom"] = "business"
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None

    @model_validator(mode="after")
    def _valid(self) -> IntroduceAs:
        try:
            introduce.check(self.kind, self.text)
        except introduce.IntroduceError as err:
            raise ValueError(f"introduce_as:{err.reason}") from None
        return self


class FollowUpDoc(_Strict):
    """Who the assistant says will follow up (app/talk_training/follow_up.py). The name only with `value: name`."""

    value: Literal["owner", "team", "name"]
    name: str | None = None

    @model_validator(mode="after")
    def _valid(self) -> FollowUpDoc:
        if self.value != "name":
            self.name = None
            return self
        try:
            self.name = follow_up_mod.check_name(self.name)
        except follow_up_mod.FollowUpError as err:
            raise ValueError(f"follow_up_with:{err.reason}") from None
        return self


class VoiceOptionsDoc(_Strict):
    """The numbers set beside one voice. The address words and the speaking style are not here: they are the workspace's `caller_address` and `tone`, one of each per workspace."""

    voice_id: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-[a-z0-9_]{1,40}$")]
    speed: Annotated[float, Field(ge=0.75, le=1.25)] | None = None
    volume: Annotated[float, Field(ge=0.5, le=1.5)] | None = None
    pitch: Annotated[float, Field(ge=-0.3, le=0.3)] | None = None
    variation: Annotated[float, Field(ge=0.3, le=0.9)] | None = None


class TalkTraining(_Strict):
    """What the Owner edits. `greeting` per language (optional; the assistant ALWAYS also says it is an AI); `address`: plain (default: the name or nothing, never "sir / madam"), sir_madam, garu
    (Telugu "...garu"), ji (Hindi "...ji")."""

    greeting: dict[Language, Said] = {}
    introduce_as: IntroduceAs = IntroduceAs()
    address: Address = "plain"          # DEPRECATED (11 Nov 2026): folded into `tone`; still read and kept, never lost
    tone: Literal["respectful", "friendly", "quick", "professional", "calm_caring", "cheerful", "confident"] | None = None   # the Owner's saved tone for calls to customers (the panel "How your assistant speaks"); None = not chosen yet (the business type decides)
    background: Literal["off", "quiet_office", "busy_office", "call_centre", "shop", "market", "showroom", "clinic_reception", "home", "street"] | None = None   # the quiet bed under the assistant's voice on calls (app/telephony/ambience.py BACKGROUNDS: all ten; 1 Dec 2026: seven of them could not be saved); None = not chosen: off
    background_volume_db: Annotated[StrictInt, Field(ge=-36, le=-14)] | None = None   # how loud that bed is (ambience.VOLUME_*); None = not chosen: the default level
    voice_options: dict[Literal["en", "te", "hi", "kn"], VoiceOptionsDoc] = {}   # what the workspace set beside its chosen voice (docs/contracts/voice-options-preview.md): kept only while that voice is the chosen one
    caller_address: Literal["when_clear", "andi_only", "sir", "madam"] | None = None   # Telugu calls: సార్ / మేడం once clear (None = this, the default), only అండీ, or the business's fixed title for every caller (sir, madam)
    say_ai_when_greeting: bool | None = None   # "Say 'AI assistant' when greeting" (owner, 20 Nov 2026; app/opening/greeting.py): None = not chosen = OFF (the name only). The honest answer when asked is never a setting.
    ai_off_undertaking: dict[str, str] | None = None   # written by the server only (app/talk_training/repository.py): when and who accepted the undertaking that allows the AI mention to be switched off
    follow_up_with: FollowUpDoc | None = None   # None: not chosen = the business type's default (the owner, or the team for a clinic or a school)
    follow_up_by_job: dict[Literal["speed_to_lead", "answer_calls", "followups", "store_visits", "offers"], FollowUpDoc] = {}   # a job's own choice (the jobs page)
    say_ai_by_job: dict[Literal["speed_to_lead", "answer_calls", "followups", "store_visits", "offers"], Literal["on", "off"]] = {}   # a job's own override of the line above (jobs catalogue, docs/contracts/jobs-detail.md): a job not listed follows the business setting; the same words as `business | on | off`, `business` = not listed
    questions: list[Ask] = []
    never_say: list[Short] = []
    say_like: list[SayLike] = []
    objections: list[Objection] = []
    examples: list[Example] = []

    @field_validator("greeting")
    @classmethod
    def _greeting(cls, value: dict[str, str]) -> dict[str, str]:
        for text in value.values():
            _no_price_or_promise(text)
            if not braces_ok(text):   # the same four placeholders as the opening line: {customer} {assistant} {business} {agent_role}
                raise ValueError("invalid")
        return value

    @field_validator("questions")
    @classmethod
    def _questions(cls, value: list[str]) -> list[str]:
        if len(value) > 8:
            raise ValueError("too_many_questions")
        return value

    @field_validator("never_say")
    @classmethod
    def _never_say(cls, value: list[str]) -> list[str]:
        if len(value) > 20:
            raise ValueError("too_many_never_say")
        if len({v.casefold() for v in value}) != len(value):
            raise ValueError("duplicate")
        return value

    @field_validator("say_like")
    @classmethod
    def _say_like(cls, value: list[SayLike]) -> list[SayLike]:
        if len(value) > 20:
            raise ValueError("too_many_say_like")
        if len({v.say.casefold() for v in value}) != len(value):
            raise ValueError("duplicate")
        return value

    @field_validator("objections")
    @classmethod
    def _objections(cls, value: list[Objection]) -> list[Objection]:
        if len(value) > 8:
            raise ValueError("too_many_objections")
        return value

    @field_validator("examples")
    @classmethod
    def _examples(cls, value: list[Example]) -> list[Example]:
        if len(value) > 5:
            raise ValueError("too_many_examples")
        return value


class TalkTrainingOut(_Strict):
    training: TalkTraining          # what is in force: the saved one, else the defaults
    saved: bool
    defaults: TalkTraining          # for "reset to defaults"
    rules: list[str]                # the platform's own rules, always on, not editable
    updated_at: datetime | None
    wording: Literal["draft"] = "draft"
    line_language: Literal["en", "te", "hi", "kn"] | None = None   # (24 Dec 2026) the language every incoming call starts in (TELEPHONY_INBOUND_LANGUAGE): practice starts there too. None: no phone side


CallLanguage = Literal["en", "te", "hi", "kn"]   # the languages a call can start in


class CallGreetingIn(_Strict):
    """The greeting of ONE call language. null takes it away: the standard first sentence is said again."""

    text: Said | None


class CallGreetingDraft(_Strict):
    """Words that are not saved yet. Any length: the rules of a save answer with the reason."""

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class CallGreetingOut(_Strict):
    language: CallLanguage
    text: str | None                # the Owner's own greeting in this language; null = none saved
    spoken: str                     # the whole first sentence a caller hears with it: the AI mention and the recording notice included (app/telephony/call_opening.py)
    line_language: CallLanguage | None   # the language this shop's calls start in; null = no phone side


class DraftIn(_Strict):
    """One sentence from the Owner: what the business is and how they like to talk."""

    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=400)]
    language: Language = "en"


class DraftOut(_Strict):
    """A DRAFT to read and change; nothing is saved. `source`: `ai` (the model wrote it) or `template` (no model answered: the pack's defaults). `dropped`: pieces of the model's answer that broke a rule."""

    training: TalkTraining
    source: Literal["ai", "template"]
    dropped: int
    saved: Literal[False] = False
    wording: Literal["draft"] = "draft"


class PracticeTurn(_Strict):
    who: Literal["customer", "assistant"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class PracticeIn(_Strict):
    """A text practice call: the turns so far (the last is the customer's), the call's language, and optionally an unsaved training to try."""

    language: Language = "te"
    turns: Annotated[list[PracticeTurn], Field(min_length=1, max_length=20)]
    training: TalkTraining | None = None
    employee_id: uuid.UUID | None = None   # this AI employee of the business answers (EMPLOYEE_COPY), with its own name, job, tone and rules; absent, or the switch off: the main assistant

    @field_validator("turns")
    @classmethod
    def _last_is_the_customer(cls, value: list[PracticeTurn]) -> list[PracticeTurn]:
        if value[-1].who != "customer":
            raise ValueError("the last turn must be the customer's")
        return value


class PracticeOut(_Strict):
    reply: str
    ended: bool        # the assistant closed the call (a bye, or the conversation was over)
    handover: bool     # the customer asked for a person: on a real call the team calls back
    simulated: Literal[True] = True
    employee_id: uuid.UUID | None = None   # the AI employee that gave this answer; absent = the main assistant (the body is then the one of before)
