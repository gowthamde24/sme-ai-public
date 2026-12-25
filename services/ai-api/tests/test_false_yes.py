"""No "yes" in front of "I don't know", and the word "facts" is never spoken (the exam of 25 Dec 2026)."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.telephony import false_yes, persona
from tests.test_general_rules import FACTS
from tests.test_price_when_asked import call


@pytest.mark.parametrize(("language", "text", "said"), [
    ("te", "అవునండీ, అది ఈ facts లో లేదు అండీ.", "అది నా దగ్గర ఉన్న వివరాల్లో లేదు అండీ."),
    ("te", "అవునండీ, బెనారస్ చీరలు ఉన్నాయా అని అడుగుతున్నారా?", "బెనారస్ చీరలు ఉన్నాయా అని అడుగుతున్నారా?"),
    ("te", "అవునండీ, ఇప్పుడు ఉన్న offer గురించి నాకు సరైన వివరాలు లేవు.", "ఇప్పుడు ఉన్న offer గురించి నాకు సరైన వివరాలు లేవు."),
    ("te", "అవునండీ, స్విమ్మింగ్ పూల్ గురించి నాకు సమాచారం లేదు,", "స్విమ్మింగ్ పూల్ గురించి నాకు సమాచారం లేదు,"),
    ("hi", "हाँ जी, वो facts में नहीं है।", "वो मेरे पास की जानकारी में नहीं है।"),
    ("kn", "ಹೌದು ರೀ, ಅದು facts ನಲ್ಲಿ ಇಲ್ಲ.", "ಅದು ನನ್ನ ಹತ್ತಿರ ಇರೋ ಮಾಹಿತಿಯಲ್ಲಿ ಇಲ್ಲ."),
    ("hi", "हाँ जी, इसके बारे में मुझे जानकारी नहीं है।", "इसके बारे में मुझे जानकारी नहीं है।"),
    ("kn", "ಹೌದು ರೀ, ಅದರ ಬಗ್ಗೆ ನನಗೆ ಗೊತ್ತಿಲ್ಲ.", "ಅದರ ಬಗ್ಗೆ ನನಗೆ ಗೊತ್ತಿಲ್ಲ."),
    ("en", "Yes, that is not in the facts, I don't know.", "That is not in the details I have, I don't know."),
])
def test_a_yes_in_front_of_not_knowing_is_not_spoken(language: str, text: str, said: str) -> None:
    assert false_yes.checked(text, language, first=True) == said
    _, voice, heard = call(language, None, raw=FACTS, business="Test Hotel")
    voice.note_caller("hello")
    voice.stream(text, language)
    assert heard.said == [said] and voice.last_said == said, "and what was said is what is remembered"


def test_yes_tell_me_to_somebody_who_wants_a_person() -> None:
    line = "అవునండీ, చెప్పండి."
    assert false_yes.checked(line, "te", first=True, caller="ప్రిన్సిపాల్ గారితో మాట్లాడాలి.") == "సరేనండీ, చెప్పండి."
    assert false_yes.checked(line, "te", first=True, caller="హలో, ఇది shop ఆ?") == line


@pytest.mark.parametrize("line", [
    "అవునండీ, పట్టు చీరలు ఉన్నాయ్.", "అవునండీ, ఆదివారం సెలవు లేదు.", "అవునండీ, రావచ్చు.", *persona.NAME_ONLY_SAID.values(), "हाँ जी, सोमवार को खुला है।", "ಹೌದು ರೀ, AC ರಿಪೇರಿ ಮಾಡ್ತೀವಿ.", "Yes, we have that. I don't know the exact price.",
    "Yes.", "ಹೌದಾ, ನನಗೆ ಗೊತ್ತಿಲ್ಲ.", "In fact we are open.", "yesterday I don't know",
])
def test_a_true_yes_stays(line: str) -> None:
    for language in ("te", "hi", "kn", "en"):
        assert false_yes.checked(line, language, first=True) == line


def test_only_the_beginning_of_a_reply_is_looked_at() -> None:
    line = "అవునండీ, నాకు తెలియదు."
    assert false_yes.checked(line, "te", first=False) == line


def test_the_line_behind_the_facts_forbids_a_yes_to_what_is_not_named() -> None:
    told = call("kn", None, raw={**FACTS, "notes": "AC, fridge and washing machine repair at the customer's home."}, business="Test Repairs")[0]
    assert told.count("also when they ask what it costs: never say that you do it or have it, nor that you don't.") == 1
