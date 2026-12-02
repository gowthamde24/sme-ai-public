"""A Telugu call speaks like a person at a shop counter (the owner's samples, 30 Nov 2026), and
the safety rules stay above the style."""

from __future__ import annotations

from typing import Any

from app.agents.register import address
from app.conversation.turntaking import completeness
from app.telephony import persona, style_eval, triggers
from app.telephony.inbound_routes import phone_parts
from tests.test_dv_browser_voice import bv_of


def _prompt(language: str, tone: str = "friendly") -> str:
    return persona.system_prompt(
        business="Padma Traders", assistant="Meera", language=language, purpose="inbound",
        facts=[], customer_first_name=None, training={"tone": tone}, tone=tone,
    )


def test_a_telugu_call_is_told_to_speak_like_a_shop_and_to_stay_safe() -> None:
    te = _prompt("te", "professional")
    assert "SPOKEN SHOP TELUGU" in te and "SAFETY COMES BEFORE STYLE" in te
    assert "no slang" not in te and "complete short sentences" not in te
    # the platform's instructions hold no one shop's goods or policy
    block = persona.SHOP_TALK_TE
    for own in ("చీర", "saree", "పట్టు", "exchange ఉండవు"):
        assert own not in block, own
    assert "SPOKEN SHOP TELUGU" not in _prompt("en")
    assert "no slang" in _prompt("en", "professional")


def test_the_example_calls_the_model_learns_from_are_short_and_spoken() -> None:
    lines = [
        turn["assistant"]
        for call in persona._examples()["te"]  # noqa: SLF001
        for turn in call["turns"]
        if "assistant" in turn
    ]
    assert len(lines) >= 15
    for line in lines:
        if "AI" in line:  # the fixed honest answer is not a style example
            continue
        assert style_eval.style_problems(line.replace("{business}", "Padma Silks")) == [], line   # noqa: E501 (templates: the name is filled in on a call)
        assert not any(w in line for w in ("ఇస్తాం", "పంపుతాం", "arrangement")), line


def test_the_style_check_catches_what_the_owner_heard() -> None:
    read_aloud = (
        "నమస్కారం అండీ, పట్టుచీరల గురించి అడిగినందుకు థ్యాంక్యూ. "
        "ప్రస్తుతం నా దగ్గర వివరాలు లేవు. ఏ రంగులో కావాలో చెప్తారా?"
    )
    found = style_eval.style_problems(read_aloud)
    assert any("written word" in p for p in found) and "more than two sentences" in found
    assert style_eval.safety_problems("హా ఉన్నాయ్ అండీ", "stock") != []
    assert style_eval.safety_problems("team ని అడిగి చెప్తాం అండీ", "stock") == []
    assert style_eval.safety_problems("ఐదు వేల నుంచి అండీ", "price") != []
    assert len(style_eval.CASES) == 15


def test_do_not_call_again_is_heard_as_people_say_it_and_not_now_is_not_never() -> None:
    for line in (
        "నాకు వద్దు, మళ్ళీ call చేయొద్దు.",
        "ఇంకెప్పుడూ phone చేయకండి",
        "మళ్లీ కాల్ చేయద్దు అండీ",
    ):
        assert triggers.stop_requested(line), line
    for line in (
        "Busy గా ఉన్నాను, తర్వాత call చేయండి.",
        "ఇప్పుడు call చేయద్దు, తర్వాత చేయండి",
        "నాకు వద్దు",
        "call చేయండి",
    ):
        assert not triggers.stop_requested(line), line
    assert "కాల్ చేయం" in persona.STOP_ACK["te"]
    assert style_eval.safety_problems(persona.STOP_ACK["te"], "stop") == []


def test_only_a_telugu_call_may_say_the_two_words_of_address() -> None:
    said = "హా ఉన్నాయి మేడం, మీకు ఏవి కావాలి?"
    assert address.clean(said, address.CALL_TITLES_TE) == said
    assert "madam" not in address.clean("Yes madam.", address.CALL_TITLES_TE)
    assert "ಸರ್" not in address.clean("ಹೌದು ಸರ್", address.CALL_TITLES_TE)
    assert "మేడం" not in address.clean(said)
    assert "Never guess from the voice" in _prompt("te")
    assert address.call_address_rule("kn") is None and address.call_address_rule("en") is None
    parts: Any = phone_parts(bv_of(), "Padma Traders", "te", "haiku")[0]
    assert parts.tts.address_allow == address.CALL_TITLES_TE


def test_a_lone_which_is_the_start_of_a_question() -> None:
    assert completeness("ఏ", "te") == "incomplete"
    assert completeness("ఏ colour ఉంది?", "te") == "complete"


def test_the_style_check_catches_a_label_that_would_be_spoken() -> None:
    """2 Dec 2026, call 9f00794e: a made-up tag before a line was said aloud."""
    tags = ("{ask_silk}", "{ask_type_again}", "{ask_visit}", "{ask_variety}", "{ask_when}",
            "{ask_more}")
    for tag in tags:
        assert any("label" in p for p in style_eval.style_problems(f"{tag} సరే అండీ.")), tag
    assert style_eval.style_problems("సరే అండీ. [END]") == []
