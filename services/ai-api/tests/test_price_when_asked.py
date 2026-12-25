"""Prices and fees wait for the question (owner, 25 Dec 2026): one general rule in the instructions of a call and of Talk now, only where prices are listed; the price guard behind it is as before."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import pytest

from app.autoreply.drafter import build_prompt
from app.employees import apply
from app.telephony import fact_pack, persona, shop_hours

PRICES = [{"name": "Class 5", "label": "Yearly fee", "period": "per_year", "paise": 3200000}]


def prompt(language: str, prices: list[dict[str, Any]], notes: str = "", employee: str = "") -> str:
    pack = fact_pack.build({"hours": {"weekly": {"mon": {"open": "10:00", "close": "18:00"}}}, "notes": notes, "faqs": [], "prices": prices})
    return persona.system_prompt(business="Test School", assistant="Asha", language=language, purpose="inbound", facts=shop_hours.facts_for(pack, language), customer_first_name=None, allow_prices=pack.has_prices, employee=employee)


@pytest.mark.parametrize("language", ["te", "kn", "hi", "en"])
def test_the_rule_stands_once_after_the_prices(language: str) -> None:
    text = prompt(language, PRICES)
    assert text.count(persona.PRICE_WHEN_ASKED) == 1
    assert "Class 5, Yearly fee: Rs 32,000 per year" in text and text.index("Rs 32,000") < text.index(persona.PRICE_WHEN_ASKED)


@pytest.mark.parametrize("language", ["te", "kn", "hi", "en"])
def test_without_a_listed_price_nothing_changes(language: str) -> None:
    text = prompt(language, [])
    assert "PRICES AND FEES" not in text and "Do not state any price or amount." in text


def test_the_rule_names_no_kind_of_business_and_keeps_the_owners_own_wish() -> None:
    assert not any(w in persona.PRICE_WHEN_ASKED.lower() for w in ("saree", "shop", "school", "clinic", "colour"))
    assert persona.PRICE_WHEN_ASKED.endswith("The owner's own notes and instructions come first: if they say not to tell prices or fees on the phone, never tell them, even when asked; if they say to tell prices first, do that.")


@pytest.mark.parametrize("note", ["Always tell the price first.", "Never tell fees on the phone, invite them to visit."])
def test_the_owners_note_about_prices_reaches_the_call_with_the_rule_that_gives_way_to_it(note: str) -> None:
    text = prompt("en", PRICES, note)
    assert note in text and "come first: if they say not to tell prices" in text


def test_going_on_to_another_item_asks_for_its_price_too() -> None:
    assert "or go on from a price question to another item (\"and the other one?\"), give the listed amount" in persona.PRICE_WHEN_ASKED


RECEPTIONIST = {"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply"]}


@pytest.mark.parametrize("limit", [{"autonomy": {"may_answer_prices": False}}, {"ask_first": ["share_price"]}, {"ask_first": ["give_discount", "share_price", "book_visit"]}])
def test_an_employee_that_may_not_state_a_price_is_not_told_to_give_it(limit: dict[str, Any]) -> None:
    lines = apply.block({**RECEPTIONIST, **limit})
    text = prompt("en", PRICES, employee=lines)
    assert lines in text and "PRICES AND FEES" not in text


@pytest.mark.parametrize("free", [{}, {"autonomy": {"may_answer_prices": True}}, {"ask_first": ["give_discount"]}, {"extra_instructions": "You never do these on your own: state a price wrongly."},
                                  {"persona_in": "my_assistant", "ask_first": ["share_price"], "autonomy": {"may_answer_prices": False}}])
def test_every_other_employee_has_the_rule(free: dict[str, Any]) -> None:
    assert persona.PRICE_WHEN_ASKED in prompt("en", PRICES, employee=apply.block({**RECEPTIONIST, **free}))


def test_whatsapp_replies_still_never_state_a_price() -> None:
    system, _ = build_prompt({"business": "Test School", "facts": [{"kind": "price", "text": "Class 5: Rs 32,000"}], "text": "What is the fee?"}, "en")
    assert "32,000" not in system and "PRICES AND FEES" not in system
