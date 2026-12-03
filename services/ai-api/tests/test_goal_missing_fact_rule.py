"""3 Dec 2026, the owner's third call: asked 'where?' the goal call answered with the shop's own name ('shop Lakshmi Narasimha Silks లో ఉంది') and a 'by the way'. Rule 14 of the goal prompt, and the mailbox word in the log. Fakes only."""

# ruff: noqa: E501
from __future__ import annotations

from app.telephony import persona


def test_the_goal_prompt_says_what_to_do_with_a_fact_it_was_not_given() -> None:
    text = persona.outbound_goal_prompt(business="Lakshmi Narasimha Silks", assistant="Bhavani", language="te", goal="Invite him to the shop.")
    assert "14. FACTS: SAY WHAT YOU WERE GIVEN, ADMIT WHAT YOU WERE NOT" in text
    for must in ("where the shop is, an address, a price, a discount, stock", "look in the goal first: if the goal states it, say it plainly, as it is written", "Only if the goal does NOT contain it", "ONE short plain sentence", "NEVER answer \"where\" with the business's own name", "by the way"):
        assert must in text, must
    assert text.index("13. LATIN LETTERS") < text.index("14. FACTS:") < text.index("BEFORE YOU ANSWER, COUNT YOUR SENTENCES"), "after the numbered rules, before the closing instruction"


def test_rule_10_still_forbids_numbers_it_was_not_given_and_the_other_rules_are_untouched() -> None:
    text = persona.outbound_goal_prompt(business="B", assistant="A", language="te", goal="g")
    assert "10. NO NUMBERS YOU WERE NOT GIVEN" in text and "9. HONESTY" in text and "1. TRUTH" in text
