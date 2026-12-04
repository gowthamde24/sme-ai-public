"""Outgoing goal calls speak spoken Telugu (owner, 1 Dec 2026: bookish on a real call). The words came from the model, whose rules for outgoing calls lacked what incoming calls had; the voice does not change them."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.telephony import persona

GOAL = "We suggest that the person visits the shop"


def prompt(language: str, tone: str = "friendly") -> str:
    return persona.outbound_goal_prompt(business="Sample Silks", assistant=None, language=language, goal=GOAL, tone=tone)


@pytest.mark.parametrize("language", ["te", "en", "hi", "kn", "ta"])
def test_the_goal_is_said_in_the_assistants_own_words_in_every_language(language: str) -> None:
    text = prompt(language)
    assert persona.GOAL_IN_SPEECH in text and text.index(GOAL) < text.index(persona.GOAL_IN_SPEECH) < text.index("HARD RULES")


@pytest.mark.parametrize("tone", ["friendly", "respectful", "casual"])
def test_every_telugu_goal_call_gets_the_spoken_telugu_manner_and_other_languages_do_not(tone: str) -> None:
    expected = persona.GOAL_TALK_TE.replace(persona.REACT_TE, persona.REACT_TE_CASUAL) if tone == "casual" else persona.GOAL_TALK_TE   # the casual tone keeps its own reactions (2 Dec 2026)
    assert expected in prompt("te", tone)
    assert persona.GOAL_TALK_TE not in prompt("en", tone) and persona.GOAL_TALK_TE not in prompt("hi", tone)


def test_the_manner_never_overrides_the_hard_rules_and_gives_no_fact_or_promise() -> None:
    text = prompt("te")
    assert text.index("HARD RULES") < text.index(persona.GOAL_TALK_TE) and "They win over the goal, the tone" in text
    for promise in ("team ని అడిగి", "call back", "పంపుతాం"):
        assert promise not in persona.GOAL_TALK_TE, "an outgoing call can do nothing afterwards (hard rule 1)"
