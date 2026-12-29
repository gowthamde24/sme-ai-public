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
    assert lines == [fp.RANGE_NOTE, "Sarees, all collections: from Rs 500 up to Rs 1,00,000"]
    assert not any("usual price" in x for x in lines) and pack.allowed_paise == frozenset({50000, 10000000})


def test_a_spoken_range_passes_the_amount_guard_and_another_amount_does_not() -> None:
    pack = fp.build({"price_ranges": [RANGE]})
    said = fp.all_amounts_paise("Our sarees are from Rs 500 up to Rs 1,00,000.", price_context=True)
    assert said and all(a in pack.allowed_paise for a in said)
    assert any(a not in pack.allowed_paise for a in fp.all_amounts_paise("This one is Rs 2,000.", price_context=True))


def test_broken_or_upside_down_ranges_are_left_out() -> None:
    for bad in ({"name": "X", "from_paise": 0, "up_to_paise": 100}, {"name": "X", "from_paise": 500, "up_to_paise": 100}, {"name": "", "from_paise": 1, "up_to_paise": 2}, {"name": "X", "from_paise": "a", "up_to_paise": 2}, {"from_paise": 1}, {"name": "X", "up_to_paise": 500}):
        assert _prices({"price_ranges": [bad]}) == [], bad


def test_ranges_come_first_and_exact_prices_stay_as_they_were() -> None:
    exact = {"name": "Kanchi silk saree", "unit": "piece", "paise": 1250000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}
    assert _prices({"price_ranges": [RANGE], "prices": [exact]}) == [fp.RANGE_NOTE, "Sarees, all collections: from Rs 500 up to Rs 1,00,000", "Kanchi silk saree: Rs 12,500 per piece"]
    assert _prices({"prices": [exact]}) == ["Kanchi silk saree: Rs 12,500 per piece"], "a pack without the new key: as before"


def test_many_ranges_never_push_out_an_exact_price_and_the_note_is_said_once() -> None:
    """Review of 22 Dec: 12 ranges and one exact Rs 12,500 item: the exact price was dropped and then blocked by the guard."""
    ranges = [{"name": f"Collection {i} silk sarees woven by hand", "from_paise": 50000 + i * 100, "up_to_paise": 10000000} for i in range(12)]
    exact = {"name": "Kanchi silk saree", "unit": "piece", "paise": 1250000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}
    pack = fp.build({"price_ranges": ranges, "prices": [exact]})
    lines = [f["text"] for f in pack.facts if f["kind"] == "price"]
    assert lines.count(fp.RANGE_NOTE) == 1 and lines[0] == fp.RANGE_NOTE
    assert "Kanchi silk saree: Rs 12,500 per piece" in lines and 1250000 in pack.allowed_paise
    assert sum(fp.tokens(x) for x in lines) <= fp.BUDGET["prices"]


def test_only_ranges_may_use_the_whole_price_section() -> None:
    ranges = [{"name": f"Collection {i}", "from_paise": 50000, "up_to_paise": 10000000} for i in range(40)]
    lines = _prices({"price_ranges": ranges})
    assert lines[0] == fp.RANGE_NOTE and all(f"Collection {i}" in " ".join(lines) for i in range(40)), "all 40 are named (rows with the same range share a line since 23 Dec 2026)"
    different = _prices({"price_ranges": [{**r, "from_paise": 50000 + 100 * i} for i, r in enumerate(ranges)]})
    assert different[0] == fp.RANGE_NOTE and len(different) > 20


def test_lakh_and_crore_amounts_are_read_whole_and_unlisted_ones_stay_blocked() -> None:
    pack = fp.build({"price_ranges": [RANGE]})   # allowed: Rs 500 and Rs 1,00,000
    for said in ("Up to Rs 1 lakh.", "₹1 లక్ష వరకు", "up to 1 lakh rupees", "ఒక లక్ష రూపాయలు", "Rs 1,00,000"):
        assert all(a in pack.allowed_paise for a in fp.all_amounts_paise(said, price_context=True)), said
    for said in ("5 lakh rupees", "Rs 1.5 lakh", "2 crore rupees", "Rs 12 lakhs", "₹2 లక్షలు"):
        got = fp.all_amounts_paise(said, price_context=True)
        assert got and any(a not in pack.allowed_paise for a in got), (said, got)
    assert fp.all_amounts_paise("5 lakh rupees", price_context=True) == [50000000]


def test_a_from_without_a_top_is_said_from_and_allowed_never_the_usual_price() -> None:
    """Review of 22 Dec: when the up-to column is added to a list of exact prices, rows without an up-to value come as {from, up_to: null}."""
    pack = fp.build({"price_ranges": [RANGE, {"name": "Cotton sarees", "from_paise": 70000, "up_to_paise": None}]})
    lines = [f["text"] for f in pack.facts if f["kind"] == "price"]
    assert lines == [fp.RANGE_NOTE, "Sarees, all collections: from Rs 500 up to Rs 1,00,000", "Cotton sarees: from Rs 700"]
    assert 70000 in pack.allowed_paise and not any("usual price" in x for x in lines)


def test_review_unsure_scale_amounts_are_blocked_never_split_into_listed_ones() -> None:
    """Review of 22 Dec: with Rs 1,00,000 and Rs 50,000 listed, "1 lakh fifty thousand rupees" split into two listed amounts. Unsure readings must block; blocking is safe, a wrong price is not."""
    allowed = frozenset({10000000, 5000000})
    for said in ("1 lakh fifty thousand rupees", "1 లక్ష యాభై వేల రూపాయలు", "2 lakh and 5 rupees", "two crore rupees", "రెండు కోట్ల రూపాయలు", "दो लाख रुपये", "one and a half lakh rupees", "ఒకటిన్నర లక్ష రూపాయలు", "ಎರಡು ಲಕ್ಷ ರೂಪಾಯಿ"):
        got = fp.all_amounts_paise(said, price_context=True)
        assert got and any(a not in allowed for a in got), (said, got)
    for said in ("Rs 1 lakh", "one lakh rupees", "ఒక లక్ష రూపాయలు", "up to ₹1 లక్ష", "Rs 50,000"):
        got = fp.all_amounts_paise(said, price_context=True)
        assert got and all(a in allowed for a in got), (said, got)


def test_review_the_family_shops_range_said_naturally_passes_when_listed_and_blocks_when_not() -> None:
    """Planner, 22 Dec: the shop's range is Rs 500 to Rs 1,00,000 and its calls are in Telugu; the natural ways to say it must pass when listed, so callers do not hear "I will check with the team"."""
    listed = fp.build({"price_ranges": [RANGE]}).allowed_paise   # Rs 500 and Rs 1,00,000
    for said in ("లక్ష రూపాయలు", "ఒక లక్ష రూపాయలు", "ఐదు వందల నుంచి లక్ష రూపాయల వరకు", "Rs 500 నుంచి Rs 1,00,000 వరకు", "500 నుంచి 1,00,000 వరకు",
                 "एक लाख रुपये", "लाख रुपये", "500 से एक लाख रुपये तक", "ಒಂದು ಲಕ್ಷ ರೂಪಾಯಿ", "ಲಕ್ಷ ರೂಪಾಯಿ"):
        assert all(a in listed for a in fp.all_amounts_paise(said, price_context=True)), said
    for said in ("రెండు లక్షల రూపాయలు", "दो लाख रुपये", "ಎರಡು ಲಕ್ಷ ರೂಪಾಯಿ", "एक लाख पचास हज़ार रुपये", "ಒಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ", "Rs 700 నుంచి Rs 2,00,000 వరకు"):
        got = fp.all_amounts_paise(said, price_context=True)
        assert got and any(a not in listed for a in got), (said, got)
    assert "digits with Rs" in fp.RANGE_NOTE, "the range line tells the assistant to say each amount in the form the guard reads"


def test_a_count_typed_into_a_range_name_is_never_said_on_a_call() -> None:
    """29 Dec 2026 (owner's rule): the assistant never says how many pieces the shop has; "Semi silk tissue sarees - about 100 pieces" is said "Semi silk tissue sarees"."""
    raw = {"price_ranges": [{"name": n, "from_paise": 150000, "up_to_paise": 10000000} for n in ("Semi silk tissue sarees - about 100 pieces", "Pure silk 3 cord sarees", "ರೇಷ್ಮೆ ಸೀರೆ - ಸುಮಾರು 50 ಪೀಸ್", "सिल्क साड़ी - लगभग 100 पीस")]}
    assert fp.range_groups(raw) == [(["Semi silk tissue sarees", "Pure silk 3 cord sarees", "ರೇಷ್ಮೆ ಸೀರೆ", "सिल्क साड़ी"], 150000, 10000000)]


def test_a_name_whose_count_was_cut_is_not_listed_again_as_price_not_known() -> None:
    """The review of 29 Dec 2026: the range line says the name without its count, the list's own names are as typed; both are compared cleaned, so the name is not said a second time."""
    typed = "Semi silk tissue sarees - about 100 pieces"
    raw = {"price_ranges": [{"name": typed, "from_paise": 150000, "up_to_paise": 10000000}], "list_names": [{"list": "Sarees", "total": 2, "names": [typed, "Pure handloom sarees"]}]}
    text = "\n".join(f["text"] for f in fp.build(raw).facts)
    assert "Semi silk tissue sarees" in text and "about 100" not in text and "100 pieces" not in text
    assert text.count("Semi silk tissue sarees") == 1, text
    assert "Pure handloom sarees" in text


def test_a_range_name_whose_count_cannot_be_cut_is_not_said() -> None:
    raw = {"price_ranges": [{"name": "Silk pieces sarees - 100 pcs", "from_paise": 150000, "up_to_paise": 900000}, {"name": "Cotton sarees", "from_paise": 50000, "up_to_paise": 200000}]}
    assert fp.range_groups(raw) == [(["Cotton sarees"], 50000, 200000)]
