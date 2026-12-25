"""A customer hears only what the shop saved (23 Dec 2026): not known is always better than an invented fact. The call's facts and its instructions, in the four languages."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from app.autoreply import list_facts
from app.telephony import fact_pack as fp
from app.telephony import persona

NOW = datetime(2026, 12, 23, 11, 0, tzinfo=fp.IST)
CALLING = {"days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}
WEEK = {"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}
FOUR = ("en", "te", "hi", "kn")


def prompt(raw: dict[str, Any], language: str, *, purpose: str = "inbound", slots: tuple[str, ...] = ()) -> str:
    pack = fp.build(raw, now=NOW)
    return persona.system_prompt(business="Example Shop", assistant="Asha", language=language, purpose=purpose, facts=list(pack.facts), customer_first_name=None, allow_prices=pack.has_prices, visit_slots=slots)


@pytest.mark.parametrize("language", FOUR)
def test_no_saved_hours_says_not_known_and_offers_a_call_back(language: str) -> None:
    text = prompt({"hours": CALLING}, language)
    assert fp.HOURS_UNKNOWN in text and persona.HOURS_UNKNOWN_SAID[language] in text
    assert "10:00" not in text and "19:00" not in text and "Right now it is" not in text
    known = prompt({"hours": {**CALLING, **WEEK}}, language)
    assert "Monday to Sunday, 9:00 to 19:00" in known and persona.HOURS_UNKNOWN_SAID[language] not in known


@pytest.mark.parametrize("language", FOUR)
def test_without_visit_times_the_caller_gives_a_wish_and_no_time_is_promised(language: str) -> None:
    text = prompt({"hours": None}, language)
    assert persona.VISIT_WISH_SAID[language] in text and "Never say that a time is free, booked or confirmed" in text and "offer ONLY" not in text
    with_slots = prompt({"hours": WEEK}, language, slots=("Tue 3 Nov 10:00",))
    assert "offer ONLY these free times" in with_slots and persona.VISIT_WISH_SAID[language] not in with_slots
    assert persona.VISIT_WISH_SAID[language] not in prompt({"hours": None}, language, purpose="payment_reminder")


@pytest.mark.parametrize("language", FOUR)
def test_a_sold_property_is_no_longer_available_and_has_no_price(language: str) -> None:
    raw = {"sold": ["Flat 301", " "], "prices": [{"name": "Flat 302", "unit": "listing", "paise": 510000000, "moq": 1, "tax_bps": None}]}
    text = prompt(raw, language)
    assert "No longer available, already sold: Flat 301." in text and persona.SOLD_SAID[language] in text and "Flat 302: Rs 5,100,000" in text
    assert persona.SOLD_SAID[language] not in prompt({"sold": []}, language)
    assert any("Flat 301" in f["text"] for f in list_facts.facts_from(raw)), "the WhatsApp reply reads it too"


def test_a_name_that_is_also_for_sale_is_not_called_sold_and_at_most_five_are_named() -> None:
    raw = {"sold": ["Flat  301", "Flat 9"], "prices": [{"name": "flat 301", "unit": "listing", "paise": 510000000, "moq": 1, "tax_bps": None}]}
    text = prompt(raw, "en")
    assert "already sold: Flat 9." in text and "flat 301: Rs 5,100,000" in text
    many = prompt({"sold": ["Plot 1", *[f"Plot {n}" for n in range(1, 9)]]}, "en")
    assert "already sold: Plot 1; Plot 2; Plot 3; Plot 4; Plot 5." in many


def test_no_example_line_promises_a_time_or_an_amount() -> None:
    for words in (persona.HOURS_UNKNOWN_SAID, persona.VISIT_WISH_SAID, persona.SOLD_SAID):
        assert tuple(words) == FOUR and not any(ch.isdigit() for line in words.values() for ch in line)
    assert "Say it like this" not in "".join(persona.unknown_rules([{"kind": "sold", "text": "x"}], language="ta", visit_slots=(), purpose="inbound"))


def test_fabric_other_and_colour_multi_are_never_read_out() -> None:
    def line(**row: Any) -> str:
        return next(f["text"] for f in fp.build({"catalogue": [{"name": "Festival saree", "occasions": [], "stock": "in_stock", **row}]}).facts if f["kind"] == "catalogue")

    assert line(fabric="other", colours=["multi"]) == "Festival saree: in stock. (no price in the catalogue)"
    assert line(fabric="soft_silk", colours=["red", "multi"]) == "Festival saree: soft silk, colours red, in stock. (no price in the catalogue)"
    assert line(fabric="other", colours=["red"], occasions=["wedding"]) == "Festival saree: colours red, for wedding, in stock. (no price in the catalogue)"


def test_an_item_with_a_known_price_never_carries_the_no_price_remark() -> None:
    """24 Dec 2026: "Green saree: Rs 15,000" and "Green saree: in stock. (no price in the catalogue)" stood in one pack."""
    def lines(**extra: Any) -> list[str]:
        raw = {"catalogue": [{"name": "Green  Saree", "stock": "in_stock"}, {"name": "Red saree", "stock": "in_stock"}], **extra}
        return [f["text"] for f in fp.build(raw).facts if f["kind"] == "catalogue"]

    price = {"name": "Green saree", "unit": "piece", "paise": 1500000, "moq": 1}
    without = "Red saree: in stock. (no price in the catalogue)"
    assert lines(prices=[price]) == ["Green Saree: in stock.", without]
    assert lines(price_ranges=[{"name": "green saree", "from_paise": 100000, "up_to_paise": 200000}]) == ["Green Saree: in stock.", without]
    assert lines() == ["Green Saree: in stock. (no price in the catalogue)", without]
    # a price whose own line was cut for room is still a known price: the remark would be untrue
    many = [{"name": f"Collection number {i} with a long name", "unit": "piece", "paise": 100000 + i, "moq": 1} for i in range(39)]
    assert lines(prices=[*many, price])[0] == "Green Saree: in stock."
