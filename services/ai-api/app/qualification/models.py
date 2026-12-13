"""Qualification: the closed forms of a job's own questions and of the rule that decides qualified, rejected or unclear (docs/contracts/qualification.md).

The owner writes at most 8 questions (an answer is a CHOICE, a NUMBER, yes/no or SHORT TEXT) and at most one rule: all of, or any of, at most 8 conditions
("question equals / is one of / is at least / is at most a value"). CODE decides the result (evaluate.py); no model ever does. The same checks are made again by the database
(app.qualification_ok), so a document that passes here is accepted there and the other way round.
"""

# ruff: noqa: E501

from __future__ import annotations

import math
import re
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

MAX_QUESTIONS = 8
MAX_CONDITIONS = 8
MAX_OPTIONS = 8
MAX_TEXT_ANSWER = 80
NUMBER_LIMIT = 1_000_000_000
KEY = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
RESULTS = ("qualified", "rejected", "unclear")
KINDS = ("speed_to_lead", "answer_calls")   # the jobs that speak to a customer on a call and may hold questions

QuestionKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,23}$")]
QuestionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value) and abs(value) <= NUMBER_LIMIT


class Question(_Strict):
    key: QuestionKey
    text: QuestionText
    type: Literal["choice", "number", "yesno", "text"]
    options: list[Option] | None = Field(default=None, max_length=MAX_OPTIONS)   # choice only: 2 to 8 words the answer must be one of
    unit: Unit | None = None                                                     # number only: how it is said ("lakh", "rupees"); a label for people, never part of the stored value
    min: float | None = None                                                    # number only: an answer outside min..max is never stored
    max: float | None = None

    @model_validator(mode="after")
    def _fits_its_type(self) -> Question:
        if self.type == "choice":
            opts = self.options or []
            if not 2 <= len(opts) <= MAX_OPTIONS or len({o.casefold() for o in opts}) != len(opts):
                raise ValueError("a choice has 2 to 8 different options")
        elif self.options is not None:
            raise ValueError("only a choice has options")
        if self.type != "number" and (self.unit is not None or self.min is not None or self.max is not None):
            raise ValueError("only a number has a unit, a minimum or a maximum")
        for bound in (self.min, self.max):
            if bound is not None and not _number(bound):
                raise ValueError("a bound is a plain number")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("the minimum is above the maximum")
        return self


Operator = Literal["equals", "in", "at_least", "at_most"]


class Condition(_Strict):
    question: QuestionKey
    op: Operator
    value: Any

    @field_validator("value")
    @classmethod
    def _plain(cls, v: Any) -> Any:
        if isinstance(v, list):
            if not 1 <= len(v) <= MAX_OPTIONS or not all(isinstance(x, str) and 1 <= len(x.strip()) <= 40 or _number(x) for x in v):
                raise ValueError("a list has 1 to 8 words or numbers")
        elif isinstance(v, str):
            if not 1 <= len(v.strip()) <= 40:
                raise ValueError("a word is 1 to 40 characters")
        elif not (isinstance(v, bool) or _number(v)):
            raise ValueError("a value is a word, a number or yes/no")
        return v


class Rule(_Strict):
    match: Literal["all", "any"]
    conditions: list[Condition] = Field(min_length=1, max_length=MAX_CONDITIONS)


class Config(_Strict):
    """What a job holds: the questions (0 to 8) and at most one rule."""

    questions: list[Question] = Field(default_factory=list, max_length=MAX_QUESTIONS)
    rule: Rule | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Config:
        keys = [q.key for q in self.questions]
        if len(set(keys)) != len(keys):
            raise ValueError("a question key is used twice")
        if self.rule is not None:
            by_key = {q.key: q for q in self.questions}
            for c in self.rule.conditions:
                q = by_key.get(c.question)
                if q is None:
                    raise ValueError(f"the rule names a question that is not in the list: {c.question}")
                _condition_fits(q, c)
        return self

    def as_document(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


def _condition_fits(q: Question, c: Condition) -> None:
    """A condition must make sense for its question's type: a number is compared by at_least / at_most / equals / in; a choice by equals / in with ITS options; yes/no by equals; text by equals / in."""
    v = c.value
    if c.op in ("at_least", "at_most"):
        if q.type != "number" or not _number(v):
            raise ValueError(f"{c.op} needs a number question and a number")
        return
    if c.op == "in":
        if not isinstance(v, list):
            raise ValueError("in needs a list")
        items: list[Any] = v
    else:
        if isinstance(v, list):
            raise ValueError("equals needs one value")
        items = [v]
    for item in items:
        if q.type == "yesno" and (c.op != "equals" or not isinstance(item, bool)):
            raise ValueError("a yes/no question is compared with equals true or false")
        if q.type == "number" and not _number(item):
            raise ValueError("a number question is compared with numbers")
        if q.type == "choice" and (not isinstance(item, str) or item.strip().casefold() not in {o.casefold() for o in q.options or []}):
            raise ValueError("a choice is compared with one of its own options")
        if q.type == "text" and not isinstance(item, str):
            raise ValueError("a text question is compared with words")


def parse(document: object) -> Config:
    """The stored or sent document as a Config (ValueError / pydantic ValidationError when it is not valid). `{}` and null are an empty config."""
    if document in (None, {}):
        return Config()
    return Config.model_validate(document)


def parse_or_empty(document: object) -> Config:
    """For reading what is stored: a document that is somehow not valid is no questions (a call is never held up by it)."""
    try:
        return parse(document)
    except ValueError:
        return Config()
