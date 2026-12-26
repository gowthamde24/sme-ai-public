"""Two real calls of 26 Dec 2026: "sarees" was written "CRS" and "green sarees" as "beans", and the assistant said yes to both; and it set nine o'clock by itself.
Whether the model follows the two instructions is for scripts/heard_wrong_cases.json (paid)."""

# ruff: noqa: E501
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.telephony import persona
from tests.test_price_when_asked import call

LANGS = ("te", "hi", "kn", "en")
CASES = json.loads((Path(__file__).resolve().parents[3] / "scripts" / "heard_wrong_cases.json").read_text(encoding="utf-8"))["cases"]


def pack(offers: list[str]) -> dict[str, Any]:
    return {"notes": "", "faqs": [], "prices": [], "list_names": [{"list": "Offers", "names": offers, "total": len(offers)}]}


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_every_call_has_both_rules_and_what_the_business_offers(case: dict[str, Any]) -> None:
    prompt = call(case["language"], None, raw=pack(case["offers"]), business="Test Business")[0]
    assert prompt.count(persona.HEARD_WRONG) == 1 and prompt.count(persona.DAY_AND_TIME) == 1 and f"\"{persona.NOT_CAUGHT_SAID[case['language']]}\"" in prompt
    assert f"Offers: {'; '.join(case['offers'])}" in prompt
    if case["want"] in ("sound_alike", "ask"):
        assert case["heard"] not in prompt and case["heard"] in case["turns"][0]["say"], "our own instructions never teach the odd word"


def test_the_cases_are_whole() -> None:
    ids = [c["id"] for c in CASES]
    assert len(set(ids)) == len(ids) and {c["language"] for c in CASES} == set(LANGS)
    assert {c["business"] for c in CASES} >= {"shop", "clinic", "school", "restaurant", "repair", "real_estate"}
    assert {c["want"] for c in CASES} == {"sound_alike", "ask", "other_thing", "offered_as_is", "photo_offer", "ask_time"}


def test_the_rules_are_general_and_short() -> None:
    both = persona.HEARD_WRONG + persona.DAY_AND_TIME
    assert not any(w in both.lower() for w in ("saree", "bean", "crs", "green")) and len(both) < 1150
    assert all(w in persona.HEARD_WRONG for w in ("number", "price", "place", "medicine", "person's name"))
    assert persona.HEARD_WRONG in call("ta", None, raw=pack(["Villa"]))[0], "a language without its own line has the rule"


@pytest.mark.parametrize("language", LANGS)
def test_the_short_question_reaches_the_caller_as_it_is(language: str) -> None:
    _, tts, heard = call(language, None, raw=pack(["Villa"]))
    tts.note_caller("బీన్స్ అన్నీ ఉన్నాయి కదా")
    tts.stream(persona.NOT_CAUGHT_SAID[language], language)
    assert " ".join(heard.said).split() == persona.NOT_CAUGHT_SAID[language].split()
