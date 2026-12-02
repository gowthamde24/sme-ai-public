"""The call style the owner approved on 1 Dec 2026 ("make this style of speaking for calls also": the saree v7 and the college samples) on an OUTGOING goal call, and the small fixes of call 9f00794e (2 Dec 2026):
react words inside the sentence, the days of the week in English, a length of time in English words, natural phrases and no advert tone, andi until the person's gender is clear; the call row's AI disclosure
(tests/test_pl_outbound.py), the stray slash in the English line. The 13 assistant lines of that call are replayed through the guards. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import re
from typing import Any

import pytest

from app import speakable
from app.talk_training.guard import GuardedTts
from app.telephony import persona, style_eval
from app.telephony.plivo_outbound import frame_goal
from app.telephony.translate import clean_translation
from tests.test_outbound_frame import Spy, speak

GOAL = "Call and ask if they are looking for silk sarees; invite them to the shop."

# the assistant lines of call 9f00794e as they were stored (tags included)
STORED = [
    "నమస్కారం అండీ, నేను Gowtham తరఫున AI assistant ని. ఒక్క నిమిషం మాట్లాడొచ్చా?",
    "{ask_silk} నమస్కారం అండీ, మేము Stack19 నుంచి call చేశాం. మీరు silk sarees చూస్తున్నారా?",
    "{ask_type} సరే అండీ.",
    "హలో, ఉన్నారా?",
    "{ask_type_again} ఆ, విన్నాం అండీ.",
    "{ask_visit} మేము Stack19 నుంచే మాట్లాడుతున్నాం అండీ, ఇక్కడే వస్తే చూడొచ్చు. ఎప్పుడు shop కి రావాలనుకుంటున్నారు?",
    "{ask_variety} ఉంటాయండి, కానీ ఎన్ని రకాలు అన్నది ఈ call లో చెప్పలేను, shop కి వస్తే చూడొచ్చు. మీకు ఏ రకం silk కావాలో చెప్తారా?",
    "{ask_when} సరే అండీ, ప్యూర్ తెలుపు silk noted వినేశాం.",
    "{ask_more} సరే అండీ, ఇంకేమైనా ఉంటే చెప్పండి.",
    "ధరలు ఈ call లో చెప్పలేనండీ, shop కి వస్తే exact price చూడొచ్చు. ఎప్పుడు రావాలనుకుంటున్నారు?",
    "Timing details ఈ call లో చెప్పలేనండీ, shop వివరాలు అక్కడే తెలుస్తాయి. మీరు ఎప్పుడు రావాలనుకుంటున్నారు?",
    "సరే అండీ, వారం తర్వాత రావొచ్చు.",
    "సరే, thank you, bye!",
]


def goal_prompt(tone: str) -> str:
    return persona.outbound_goal_prompt(business="Stack19", assistant="Bhavani", language="te", goal=frame_goal(GOAL), tone=tone, opening="x", person_name=None, person_gender=None, caller_address=None)


@pytest.mark.parametrize("tone", ["respectful", "friendly"])
def test_the_goal_call_prompt_carries_the_whole_call_style(tone: str) -> None:
    prompt = goal_prompt(tone)
    assert "REACT RESPECTFULLY" in prompt and "అవునండీ" in prompt and "INSIDE the same sentence" in prompt   # a respectful reaction inside the sentence (2 Dec 2026: no bare ఆ / ఆహా / ఓహో)
    assert "Monday" in prompt and "never సోమవారం" in prompt                                           # the days of the week in English
    assert "TIMES AND COUNTS" in prompt and "two years" in prompt and "never రెండు years" in prompt   # a length of time in English words
    assert "NATURAL, NOT AN ADVERT" in prompt and "full natural phrases" in prompt                    # natural phrases, no advert
    assert "చేశాం" in prompt and "చేశాము" in prompt                                                    # spoken verb endings, never the written ones
    if tone == "friendly":   # the default goal tone: సార్ / మేడం only once clear, otherwise అండీ (the address setting, 5372c11a)
        assert "ONLY when it is clear" in prompt and "సార్" in prompt and "మేడం" in prompt
    else:   # respectful: no title at all while the gender is not known
        assert "no sir, no madam" in prompt and "gender is not known" in prompt


def test_the_inbound_prompt_has_the_same_two_points() -> None:
    prompt = persona.system_prompt(business="Stack19", assistant="Bhavani", language="te", purpose="inbound", facts=[], customer_first_name=None)
    assert "TIMES AND COUNTS" in prompt and "NATURAL, NOT AN ADVERT" in prompt and "REACT RESPECTFULLY" in prompt


def test_the_thirteen_stored_lines_replayed_through_the_guards_are_clean_and_say_andi_for_an_unknown_gender() -> None:
    for line in STORED:
        spy = Spy()
        guard = GuardedTts(spy, [], goal_tone="friendly")
        said = speak(guard, spy, line)
        assert "{" not in said and "ask_" not in said, (line, said)
        assert "సార్" not in said and "మేడం" not in said and "sir" not in said.lower().split() and "madam" not in said.lower().split(), (line, said)   # gender unknown: అండీ only
        assert "రెండు years" not in said
        assert speakable.clean(line) == " ".join(re.sub(r"\{[a-z_]+\}", "", line).split()), line
        assert not [p for p in style_eval.style_problems(speakable.clean(line)) if "label" in p or "address" in p], line


def test_the_example_calls_the_model_learns_from_never_say_a_length_of_time_in_telugu_words() -> None:
    # (a prompt rule, not a filter: what the example calls the model learns from say is what is held to it)
    for example in persona._examples()["te"]:   # noqa: SLF001
        for turn in example["turns"]:
            assert "రెండు years" not in str(turn.get("assistant", ""))


# ---------------------------------------------------------------------------------------------------------------------------------- the English line
@pytest.mark.parametrize("said", ["The timing details can't be shared on this call/; they'll be available at the shop itself.", "Timing details can't be shared on this call /; they'll be at the shop.", "Okay, sure /"])
def test_a_stray_slash_before_a_mark_is_not_in_the_english_line(said: str) -> None:
    got = clean_translation(said, "Timing details ఈ call లో చెప్పలేనండీ, shop వివరాలు అక్కడే తెలుస్తాయి.")
    assert got is not None and "/" not in got
    assert "call; they'll" in got or got == "Okay, sure"


def test_a_slash_that_means_something_stays() -> None:
    for said in ("It is open 24/7 at the shop.", "Bring the card and/or the receipt."):
        got: Any = clean_translation(said, "షాప్ 24 గంటలు")
        assert got == said
