"""A "from ... up to ..." price range of a sell list reaches a call as ONE line with both amounts allowed and never as "the usual price" (migration 20261231998670, 22 Dec 2026: the shop's lowest price, Rs 500,
reached the call as the usual price). The ranges come in the pack's own key, price_ranges; an older pack without it is read as before."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

from app.telephony import fact_pack as fp

RANGE = {"name": "Sarees, all collections", "from_paise": 50000, "up_to_paise": 10000000}


def _prices(raw: dict[str, Any]) -> list[str]:
    return [f["text"] for f in fp.build(raw).facts if f["kind"] == "price"]


def test_indian_grouping() -> None:
    assert [fp.rupees_in(p) for p in (50000, 125000, 10000000, 1000000000, 99, 12345678)] == ["Rs 500", "Rs 1,250", "Rs 1,00,000", "Rs 1,00,00,000", "Rs 0.99", "Rs 1,23,456.78"]


def test_a_range_is_one_line_with_both_amounts_and_never_the_usual_price() -> None:
    pack = fp.build({"price_ranges": [RANGE]})
    lines = [f["text"] for f in pack.facts if f["kind"] == "price"]
    assert lines == ["Sarees, all collections: from Rs 500 up to Rs 1,00,000 (a price range: say both amounts; it depends on the piece, so never name one of them as the price)"]
    assert "usual price" not in lines[0] and pack.allowed_paise == frozenset({50000, 10000000})


def test_a_spoken_range_passes_the_amount_guard_and_another_amount_does_not() -> None:
    pack = fp.build({"price_ranges": [RANGE]})
    said = fp.all_amounts_paise("Our sarees are from Rs 500 up to Rs 1,00,000.", price_context=True)
    assert said and all(a in pack.allowed_paise for a in said)
    assert any(a not in pack.allowed_paise for a in fp.all_amounts_paise("This one is Rs 2,000.", price_context=True))


def test_broken_or_upside_down_ranges_are_left_out() -> None:
    for bad in ({"name": "X", "from_paise": 0, "up_to_paise": 100}, {"name": "X", "from_paise": 500, "up_to_paise": 100}, {"name": "", "from_paise": 1, "up_to_paise": 2}, {"name": "X", "from_paise": "a", "up_to_paise": 2}, {"from_paise": 1}):
        assert _prices({"price_ranges": [bad]}) == [], bad


def test_ranges_come_first_and_exact_prices_stay_as_they_were() -> None:
    exact = {"name": "Kanchi silk saree", "unit": "piece", "paise": 1250000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}
    assert _prices({"price_ranges": [RANGE], "prices": [exact]}) == [_prices({"price_ranges": [RANGE]})[0], "Kanchi silk saree: Rs 12,500 per piece"]
    assert _prices({"prices": [exact]}) == ["Kanchi silk saree: Rs 12,500 per piece"], "a pack without the new key: as before"
