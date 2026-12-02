"""No bare "ఆ" in front of a reply or between the replies (2 Dec 2026: the owner's mother, an older person, heard an "aaa" on the staging calls and found it rude and lazy). A reaction is a full respectful word with
the polite word; "ఓహో అండీ" at most once a call; the casual tone keeps its reactions. The stored lines of calls 9f00794e and 94d1b9fb are replayed. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import re

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony import backchannel, persona, tone
from app.telephony.plivo_outbound import frame_goal
from app.telephony.reactions import Reactions
from tests.test_outbound_frame import Spy, speak

BARE_START = re.compile(r"^\s*(?:ఆహా|ఓహో|ఆఁ|ఆ|ఊ|హ్మ్|హా)\s*(?:[,.!…]|\.\.\.)")


def f(text: str, r: Reactions | None = None, language: str = "te") -> str:
    return (r or Reactions()).filter(text, language)


def test_a_bare_interjection_in_front_of_a_reply_is_taken_out_and_the_sentence_is_kept() -> None:
    assert f("ఆ, విన్నాం అండీ.") == "విన్నాం అండీ."                    # call 9f00794e, the reply to "Hello"
    assert f("ఆహా! సరే అండీ, రావచ్చు.") == "సరే అండీ, రావచ్చు."
    assert f("హా. ఉన్నాయ్ అండీ.") == "ఉన్నాయ్ అండీ."
    assert f("ఓహో, bank లో. Degree అయిందా?") == "bank లో. Degree అయిందా?"
    assert f("ఓహో bank లో. Degree అయిందా?") == "bank లో. Degree అయిందా?"   # a reaction with no polite word
    assert f("ఆ… చెప్పండి అండీ.") == "చెప్పండి అండీ."
    assert f("ఆ.") == "" and f("ఆహా!") == ""                            # nothing else was there: nothing is spoken


def test_a_word_that_only_looks_like_one_stays() -> None:
    assert f("ఆ details ఈ call లో ఇవ్వలేనండీ.") == "ఆ details ఈ call లో ఇవ్వలేనండీ."    # call 94d1b9fb: "ఆ" = "that"
    for ok in ("అవునండీ, చాలా వెరైటీస్ ఉన్నాయి.", "సరే అండీ, Saturday వస్తారు.", "అలాగేనండీ, చూద్దాం.", "ఆహారం ఉంటుంది అండీ."):
        assert f(ok) == ok


def test_ooho_andi_is_said_once_in_a_call_and_only_then() -> None:
    r = Reactions()
    assert f("ఓహో అండీ, రావచ్చు.", r) == "ఓహో అండీ, రావచ్చు."
    assert f("ఓహో అండీ, Saturday రండి.", r) == "Saturday రండి."
    assert f("ఓహో అండీ.", r) == ""
    assert Reactions().filter("ఓహో అండీ, రావచ్చు.", "te") == "ఓహో అండీ, రావచ్చు.", "a new call may say it once again"


def test_other_languages_and_the_casual_tone_are_left_alone() -> None:
    assert f("Hmm, okay.", language="en") == "Hmm, okay." and f("हम्म, ठीक है।", language="hi") == "हम्म, ठीक है।"
    assert Reactions(enabled=False).filter("ఆ, విన్నాం అండీ.", "te") == "ఆ, విన్నాం అండీ."


LINES = [   # the assistant lines of both stored calls, as the model wrote them (tags already taken out)
    "నమస్కారం అండీ, నేను Gowtham తరఫున AI assistant ని. ఒక్క నిమిషం మాట్లాడొచ్చా?", "సరే అండీ.", "హలో, ఉన్నారా?", "ఆ, విన్నాం అండీ.", "మేము Stack19 నుంచే మాట్లాడుతున్నాం అండీ.",
    "ఉంటాయండి, కానీ ఎన్ని రకాలు అన్నది ఈ call లో చెప్పలేను.", "సరే అండీ, ఇంకేమైనా ఉంటే చెప్పండి.", "ఆ details ఈ call లో ఇవ్వలేనండీ. మీరు ఎప్పుడు రావచ్చో చెప్పండి.",
    "ఏ రోజు రావచ్చో చెప్పండి అండీ, Monday లేదా Saturday అయినా పర్వాలేదు.", "అవునండీ, చాలా వెరైటీస్ ఉన్నాయి.", "సరే అండీ, Saturday వస్తారు. థాంక్స్, bye!",
]


def test_the_stored_lines_of_both_calls_have_no_bare_interjection_when_they_are_spoken_and_keep_every_other_word() -> None:
    for line in LINES:
        spy = Spy()
        guard = GuardedTts(spy, [], goal_tone="friendly")
        said = speak(guard, spy, line)
        assert not BARE_START.match(said), (line, said)
        if line.startswith("ఆ, "):
            assert said.startswith("విన్నాం అండీ") and guard.reactions.stripped == 1
        else:
            assert guard.reactions.stripped == 0, line
        if line.startswith("ఆ details"):
            assert said.startswith("ఆ details")


def test_the_casual_tone_keeps_its_reactions() -> None:
    spy = Spy()
    guard = GuardedTts(spy, [], goal_tone="casual", respectful_reactions=False)
    assert speak(guard, spy, "ఆ, చెప్పు.").startswith("ఆ")


# ---------------------------------------------------------------------------------------------------------------------------------- what the model and the canned lines are told
def test_the_reaction_rule_is_respectful_by_default_and_the_old_one_only_for_the_casual_tone() -> None:
    assert "REACT RESPECTFULLY" in persona.REACT_TE and "NEVER a bare" in persona.REACT_TE and "అవునండీ" in persona.REACT_TE and "at most ONCE" in persona.REACT_TE
    assert "REACT LIKE A PERSON" in persona.REACT_TE_CASUAL
    for chosen in ("friendly", "respectful"):
        prompt = persona.outbound_goal_prompt(business="Stack19", assistant="Bhavani", language="te", goal=frame_goal("Ask about silk sarees"), tone=chosen, opening="x", person_name=None, person_gender=None, caller_address=None)
        assert "REACT RESPECTFULLY" in prompt and "REACT LIKE A PERSON" not in prompt, chosen
    casual = persona.outbound_goal_prompt(business="Stack19", assistant="Bhavani", language="te", goal=frame_goal("Ask about silk sarees"), tone="casual", opening="x", person_name=None, person_gender=None, caller_address=None)
    assert "REACT LIKE A PERSON" in casual
    inbound = persona.system_prompt(business="Stack19", assistant="Bhavani", language="te", purpose="inbound", facts=[], customer_first_name=None)
    assert "REACT RESPECTFULLY" in inbound and "starting with హా" not in inbound and "You: హా " not in inbound


def test_the_canned_lines_and_the_listening_sounds_have_no_bare_interjection_for_a_respectful_call() -> None:
    assert persona.INTERRUPTED_ACK["te"] == "చెప్పండి అండీ"
    for chosen in ("respectful", "friendly", "quick"):
        assert not BARE_START.match(tone.INTERRUPTED_TE[chosen] + "."), chosen
    assert all("ండీ" in w or "ండి" in w for w in backchannel.words_of("te")) and len(backchannel.words_of("te")) >= 3
    assert backchannel.words_of("te", respectful=False) == backchannel.CASUAL_TE and any(w.startswith(("ఆ.", "హా.")) for w in backchannel.CASUAL_TE)
    assert backchannel.words_of("en") == ("Hmm.", "Okay.", "I see.")


@pytest.mark.parametrize("word", backchannel.words_of("te"))
def test_each_listening_word_is_a_full_word_not_a_lone_interjection(word: str) -> None:
    assert len(word.rstrip(".")) >= 6 and not BARE_START.match(word)


# ---------------------------------------------------------------------------------------------------------------------------------- the learned pause (the "lazy" feel): capped at 600 ms and falling back after quick turns
def test_the_learned_quiet_is_capped_at_the_phones_600_and_falls_back_after_two_quick_turns() -> None:
    from app.conversation.turntaking import PauseModel

    pm = PauseModel(highest=600)
    pm.observe_gap(1200)
    pm.observe_gap(1300)
    assert pm.silence_ms(350) == 600, "the old cap was 900: a speaker who pauses a second no longer waits 900 ms for every later turn"
    pm.note_turn(False)
    assert pm.silence_ms(350) == 600, "one quick turn changes nothing"
    pm.note_turn(False)
    assert 350 < pm.silence_ms(350) < 600, "two quick turns in a row: half the way back"
    pm.note_turn(False)
    pm.note_turn(False)
    assert pm.silence_ms(350) == 350, "four: all the way back to the language's base"
    pm.observe_gap(1100)
    assert pm.silence_ms(350) == 600, "a new pause in the middle of a turn brings it back in full"
    assert PauseModel().silence_ms(350) == 350 and PauseModel(gaps_ms=[5000, 5000]).silence_ms(350) == 900, "the default model (the browser tests) is unchanged"


def test_a_turn_with_a_pause_inside_it_is_not_a_quick_turn() -> None:
    from app.conversation.turntaking import PauseModel

    pm = PauseModel(highest=600)
    pm.observe_gap(1200)
    pm.observe_gap(1300)
    pm.note_turn(False)
    pm.note_turn(True)
    pm.note_turn(False)
    assert pm.silence_ms(350) == 600


def test_the_setting_reaches_the_conversation_and_is_in_the_hosting_list() -> None:
    from app.browser_voice.limits import Limits
    from app.config import Settings

    assert Limits().pause_cap_ms == 600 and Settings().browser_voice_pause_cap_ms == 600
    with pytest.raises(ValueError):
        Settings(browser_voice_pause_cap_ms=200)
