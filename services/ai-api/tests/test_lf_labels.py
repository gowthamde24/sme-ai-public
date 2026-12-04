"""The four words instead of points (docs/contracts/find-customers-labels.md): worked out from the
stored decision and the owner's bar; nothing of Google's in a reason."""

from __future__ import annotations

from typing import Any

import pytest

from app.lead_finder import decide, labels
from app.lead_finder.sources import Place


def row(**over: Any) -> dict[str, Any]:
    base = {"decision_reason": "fit_high", "fit_score": 80, "suppressed": False,
            "fit_reason": "Boutique; we have Kanjivaram in stock",
            "stock_match": {"matched": ["Kanjivaram", "Soft silk", "Cotton"], "low": []}}
    return {**base, **over}


@pytest.mark.parametrize(("given", "label"), [
    ({}, "strong_match"),
    ({"decision_reason": "first_calls"}, "strong_match"),
    ({"fit_score": 74}, "possible_match"),
    ({"stock_match": {"matched": []}, "decision_reason": "no_stock_match"}, "possible_match"),
    ({"decision_reason": "competitor", "fit_score": 20}, "check_first"),
    ({"decision_reason": "very_large"}, "check_first"),
    ({"decision_reason": "low_stock", "stock_match": {"matched": []}}, "check_first"),
    ({"decision_reason": "not_a_buyer", "fit_score": 90}, "not_a_match"),
    ({"decision_reason": "fit_low", "fit_score": 49}, "not_a_match"),
    ({"fit_score": None}, "not_a_match"),
])
def test_one_label_each(given: dict[str, Any], label: str) -> None:
    assert labels.label_of(row(**given), 75) == label


def test_the_label_follows_the_owners_bar() -> None:
    assert labels.label_of(row(fit_score=70), 75) == "possible_match"
    assert labels.label_of(row(fit_score=70), 65) == "strong_match"


def test_a_business_type_that_sells_no_stock_needs_no_stock_match() -> None:
    assert labels.label_of(row(stock_match=None), 75, uses_stock=False) == "strong_match"
    assert labels.label_of(row(stock_match=None), 75) == "possible_match"


def test_a_block_is_a_note_beside_the_label() -> None:
    assert labels.blocks_of(row(decision_reason="no_phone")) == ["no_phone"]
    assert labels.blocks_of(row(decision_reason="contacted_recently")) == ["contacted_recently"]
    assert labels.blocks_of(row(suppressed=True)) == ["do_not_call"]
    assert labels.blocks_of(row(decision_reason="suppressed", suppressed=True)) == ["do_not_call"]
    assert labels.blocks_of(row()) == []


def test_reasons_are_our_own_words_and_the_owners_own_items() -> None:
    assert labels.reasons_of(row(), "strong_match") == [
        {"code": "buyer_type", "buyer": "Boutique"},
        {"code": "may_need", "items": ["Kanjivaram", "Soft silk"]}]
    assert labels.reasons_of(row(), "not_a_match") == []
    assert labels.reasons_of(row(fit_reason="Business; not a buyer of what we sell",
                                 stock_match=None), "possible_match") == []


def test_the_stored_line_holds_no_review_count_and_no_google_category() -> None:
    place = Place(place_id="p", name="X", category="Saree shop", area="A", lat=None,
                         lng=None, phone=None, website=None, rating=4.6, review_count=321)
    line = decide.reason_line(None, decide.StockMatch(), place)
    assert line == "Business; not a buyer of what we sell"
