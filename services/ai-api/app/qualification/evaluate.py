"""The rule, decided by CODE: qualified, rejected or unclear (docs/contracts/qualification.md). No model is involved at any point.

Each condition is true, false or UNKNOWN (the needed answer is missing). `all`: one false condition rejects (whatever else is missing); otherwise one unknown makes it unclear; otherwise qualified.
`any`: one true condition qualifies; otherwise one unknown makes it unclear; otherwise rejected. A rule never guesses a missing answer."""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.qualification.models import Condition, Config, Question, Rule


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return isinstance(a, int | float) and isinstance(b, int | float) and float(a) == float(b)


def condition_holds(cond: Condition, answers: Mapping[str, Any]) -> bool | None:
    """True, False, or None when the question was not answered."""
    got = answers.get(cond.question)
    if got is None:
        return None
    if cond.op == "equals":
        return _same(got, cond.value)
    if cond.op == "in":
        return any(_same(got, v) for v in cond.value)
    if isinstance(got, bool) or not isinstance(got, int | float):
        return None   # a stored value of the wrong kind is no answer
    return bool(got >= cond.value if cond.op == "at_least" else got <= cond.value)


def decide(rule: Rule, answers: Mapping[str, Any]) -> str:
    results = [condition_holds(c, answers) for c in rule.conditions]
    if rule.match == "all":
        if any(r is False for r in results):
            return "rejected"
        return "unclear" if any(r is None for r in results) else "qualified"
    if any(r is True for r in results):
        return "qualified"
    return "unclear" if any(r is None for r in results) else "rejected"


def result_for(config: Config, answers: Mapping[str, Any]) -> str | None:
    """The stored word for a call, or None when the job has no rule (then nothing is stored and today's definition of qualified stands)."""
    return decide(config.rule, answers) if config.rule is not None else None


def question_dicts(config: Config) -> list[dict[str, Any]]:
    """The questions as the call's record reads them (keys, types, the owner's words, a choice's options and a number's bounds): what `outcome.clean_answers` validates an answer against."""
    return [{k: v for k, v in q.model_dump(mode="json", exclude_none=True).items()} for q in config.questions]


def question_by_key(config: Config) -> dict[str, Question]:
    return {q.key: q for q in config.questions}
