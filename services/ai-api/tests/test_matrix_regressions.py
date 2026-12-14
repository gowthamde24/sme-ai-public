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
