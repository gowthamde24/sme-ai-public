"""28 Dec 2026, the two rules of the "do not call me" words, proven on thousands of sentences made of parts (tests/refusal_compare.py) against the answers of before:
1. never lose one: what was "stop" is at least "unsure", but for the ordinary lists and papers, and somebody else's phone when THEY rang us;
2. never block somebody who asks for a call: a new "stop" only where nothing is said besides the refusal, and never where the wish comes last."""

# ruff: noqa: E501

from __future__ import annotations

from collections import Counter

import pytest

from app.telephony.triggers import THEY_RANG, refusal_kind
from tests.refusal_compare import Sentence, before, sentences

ALL = list(sentences())
OLD = before()
LETTER = {"stop": "s", "unsure": "u", None: "n"}


def read(they_rang: bool) -> list[tuple[Sentence, str, str]]:
    THEY_RANG.set(they_rang)
    return [(one, was, LETTER[refusal_kind(one.text)]) for one, was in zip(ALL, OLD, strict=True)]


@pytest.mark.parametrize("they_rang", [True, False])
def test_the_two_rules(they_rang: bool) -> None:
    got = read(they_rang)
    print(they_rang, len(got), sorted(Counter(was + ">" + now for _, was, now in got).items()))   # noqa: T201 - the numbers, with -s
    lost = [one.text for one, was, now in got if was == "s" and now == "n" and not one.ordinary and not (they_rang and one.somebody)]
    assert lost == [], "rule 1"
    blocked = [one.text for one, was, now in got if was != "s" and now == "s" and (not one.only or one.kind == "wish_last")]
    assert blocked == [], "rule 2"
    assert [one.text for one, _, now in got if one.ordinary and now != "n"] == [], "and the ordinary lists are nothing"
