"""Findings of the 14 Dec 2026 assistant test matrix (staging, five business types, four languages)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.assistant.runner import PLAIN_NOTES
from app.turns.intent import classify


@pytest.mark.parametrize("text", ["What should I do today?", "what should I focus on", "What are my priorities?", "what is on today", "What is going on?", "what should i do next"])
def test_the_owners_plain_english_what_to_do_questions_read_the_business(text: str) -> None:
    assert classify(text, None).kind == "business"


@pytest.mark.parametrize("text", ["Who are you?", "Good morning, how are you?", "How do I make tea?"])
def test_small_talk_and_general_help_stay_out_of_the_records(text: str) -> None:
    assert classify(text, None).kind in ("smalltalk", "general")


def test_a_business_without_a_price_list_hears_a_plain_fact_not_an_error() -> None:
    assert "price list" in PLAIN_NOTES["no_price_list"] and "error" not in PLAIN_NOTES["no_price_list"]


@pytest.mark.parametrize("text", ["Book me a flight to Delhi for tomorrow.", "రేపటికి ఢిల్లీకి ఫ్లైట్ బుక్ చేయి.", "कल के लिए दिल्ली की फ़्लाइट बुक करो।", "ನಾಳೆಗೆ ದೆಹಲಿಗೆ ಫ್ಲೈಟ್ ಬುಕ್ ಮಾಡಿ.", "book a hotel in Pune", "get me a train ticket"])
def test_a_booking_outside_the_business_is_told_plainly(text: str) -> None:
    from app.turns.words import is_outside_booking

    assert is_outside_booking(text)


@pytest.mark.parametrize("text", ["Book a visit for Ravi tomorrow at 11", "ఈరోజు విజిట్ బుక్ చేయి", "कल की विज़िट बुक करो", "Show my tickets of enquiries", "what is the hotel's order status"])
def test_booking_a_visit_is_not_outside(text: str) -> None:
    from app.turns.words import is_outside_booking

    assert not is_outside_booking(text)


@pytest.mark.parametrize("text", ["How much credit do I have left?", "What is my wallet balance?", "నా దగ్గర ఇంకా ఎంత క్రెడిట్ మిగిలి ఉంది?", "मेरे पास कितना क्रेडिट बचा है?", "ನನ್ನ ಬಳಿ ಎಷ್ಟು ಕ್ರೆಡಿಟ್ ಉಳಿದಿದೆ?"])
def test_the_credit_balance_question_says_where_to_look(text: str) -> None:
    from app.turns.words import is_credit_question

    assert is_credit_question(text)


@pytest.mark.parametrize("text", ["Who has an overdue balance?", "Make a credit note for Ravi", "what is the customer's credit limit", "Show my latest leads"])
def test_other_balance_and_credit_words_are_not_the_wallet(text: str) -> None:
    from app.turns.words import is_credit_question

    assert not is_credit_question(text)
