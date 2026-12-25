"""Prices and fees wait for the question (owner, 25 Dec 2026): one general rule in the instructions of a call and of Talk now, only where prices are listed; the price guard behind it is as before."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import pytest

from app.autoreply.drafter import build_prompt
from app.telephony import fact_pack, persona, shop_hours

PRICES = [{"name": "Class 5", "label": "Yearly fee", "period": "per_year", "paise": 3200000}]


def prompt(language: str, prices: list[dict[str, Any]], notes: str = "") -> str:
    pack = fact_pack.build({"hours": {"weekly": {"mon": {"open": "10:00", "close": "18:00"}}}, "notes": notes, "faqs": [], "prices": prices})
    return persona.system_prompt(business="Test School", assistant="Asha", language=language, purpose="inbound", facts=shop_hours.facts_for(pack, language), customer_first_name=None, allow_prices=pack.has_prices)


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
    assert "If the owner's own notes or instructions say to tell prices first, follow them." in persona.PRICE_WHEN_ASKED
    assert "Always tell the price first." in prompt("en", PRICES, "Always tell the price first.")


def test_whatsapp_replies_still_never_state_a_price() -> None:
    system, _ = build_prompt({"business": "Test School", "facts": [{"kind": "price", "text": "Class 5: Rs 32,000"}], "text": "What is the fee?"}, "en")
    assert "32,000" not in system and "PRICES AND FEES" not in system
