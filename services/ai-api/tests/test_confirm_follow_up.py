"""1 Dec 2026: "the team will confirm" is a line the call's own instructions tell the model to say, and it opened no follow-up item. Every call-back line the instructions or the fixed lines give must open one,
whoever is named as following up. The Kannada, Tamil, Malayalam and Marathi lines are drafts that no native speaker has read."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.talk_training import follow_up as follow_up_mod
from app.telephony import persona, promises

PEOPLE = {"team": follow_up_mod.TEAM, "owner": follow_up_mod.FollowUp("owner"), "name_with_garu": follow_up_mod.FollowUp("name", "Lakshmi గారు"), "name": follow_up_mod.FollowUp("name", "Ravi")}
# what OUR instructions put in the assistant's mouth (persona.py); the test below fails if the instructions stop saying them
SAID_BY_INSTRUCTION = {
    "the team will call back": "The team will call back about it.",
    "the team will call them back": "The team will call you back.",
    "the team will get back to them": "The team will get back to you.",
    "the team can get back to you": "The team can get back to you.",
    "Say the team will confirm the visit.": "The team will confirm the visit.",
}
PROMISES = [
    "Our team will confirm the visit.",
    "Someone from the team will confirm.",
    "We'll confirm the time with you.",
    "The owner will call you and confirm.",
    "మా team మీకు confirm చేస్తారు అండీ.",
    "Owner గారు confirm చేస్తారు అండీ.",
    "మా వాళ్ళు కన్ఫర్మ్ చేసి చెప్తారు.",
    "हमारी टीम आपको कन्फर्म करेगी।",
    "टीम से कोई पक्का करेंगे।",
    "ನಮ್ಮ team confirm ಮಾಡ್ತಾರೆ.",
    "எங்க team confirm பண்ணுவாங்க.",
    "ഞങ്ങളുടെ team confirm ചെയ്യും.",
    "आमची team confirm करतील.",
]
NOT_PROMISES = [
    "Can you confirm your number?",
    "Please confirm the time.",
    "Before we go on, can you confirm the date?",
    "Did the team confirm it with you?",
    "The team has already confirmed it.",
    "The team will not confirm prices on a call.",
    "I cannot say the team will confirm that.",
    "When you confirm, we are open till nine.",
    "మీరు confirm చేస్తారా అండీ?",
    "Time confirm చేయండి అండీ.",
    "మా team ఇప్పటికే confirm చేశారు.",
    "आप कन्फर्म करेंगे?",
    "टीम ने कन्फर्म किया है।",
    "टीम कन्फर्म नहीं करेगी।",
    "ನೀವು confirm ಮಾಡ್ತೀರಾ?",
    "நீங்க confirm பண்ணுவீங்களா?",
]


@pytest.mark.parametrize("line", PROMISES)
def test_somebody_will_confirm_opens_a_follow_up(line: str) -> None:
    assert promises.follow_up_promised([line]), line


@pytest.mark.parametrize("line", NOT_PROMISES)
def test_talk_of_confirming_that_promises_nothing_opens_none(line: str) -> None:
    assert not promises.follow_up_promised([line]), line


def test_the_instructions_still_say_the_lines_tested_here() -> None:
    text = persona.system_prompt(business="Sri Varnika Silks", assistant="Asha", language="en", purpose="inbound", goal=None, facts=[], allow_prices=False, customer_first_name=None, visit_slots=("Wed 3 Dec, 11:00 AM",))
    for phrase in ("say the team will call back", "say the team will call them back", "say the team will get back to them", "that the team can get back to them", "Say the team will confirm the visit."):
        assert phrase in text, phrase


@pytest.mark.parametrize("who", sorted(PEOPLE))
@pytest.mark.parametrize("instruction", sorted(SAID_BY_INSTRUCTION))
def test_every_line_the_instructions_ask_for_opens_a_follow_up_whoever_follows_up(who: str, instruction: str) -> None:
    person = PEOPLE[who]
    said = follow_up_mod.in_rules(SAID_BY_INSTRUCTION[instruction], person, "en")
    assert promises.follow_up_promised([said], person.name), said


@pytest.mark.parametrize("who", sorted(PEOPLE))
@pytest.mark.parametrize("language", ["en", "te", "hi", "kn", "ta", "ml", "mr"])
def test_the_fixed_call_back_and_ask_and_tell_lines_open_a_follow_up(who: str, language: str) -> None:
    person = PEOPLE[who]
    for said in (follow_up_mod.callback_line(language, person), follow_up_mod.deflect_line(language, person)):
        assert promises.follow_up_promised([said], person.name), said
    example = follow_up_mod.in_rules("team ని అడిగి చెప్తాం అండీ.", person, "te")
    assert promises.follow_up_promised([example], person.name), example


QUESTIONS_TO_THE_CALLER = ["మీ పేరు చెప్తారా?", "మీ number చెప్తారా అండీ?", "మీ number ఇస్తారా?", "మీ details పంపిస్తారా?", "మీరు confirm చేస్తారా అండీ?", "Time confirm చేస్తారా?"]
REAL_PROMISES = ["మీ number ఇస్తాం.", "మీ పేరు చెప్తాను.", "మీ details పంపిస్తాం అండీ.", "మీ message పాస్ చేస్తాను.", "టైం confirm చేస్తాను.", "మీ number share చేస్తాం."]


@pytest.mark.parametrize("line", QUESTIONS_TO_THE_CALLER)
def test_asking_the_caller_for_a_name_or_a_number_is_no_promise(line: str) -> None:
    """1 Dec 2026: the patterns matched the stem of "చెప్తా", "ఇస్తా", "చేస్తా" inside the question forms, so asking for a name was blocked on a call we place and opened a false follow-up on one that rang us."""
    assert promises.find(line) is None and not promises.follow_up_promised([line]), line


@pytest.mark.parametrize("line", REAL_PROMISES)
def test_the_first_person_promises_are_still_found(line: str) -> None:
    assert promises.find(line) is not None, line
