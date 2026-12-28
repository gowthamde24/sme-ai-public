# ruff: noqa: E501
"""Quotes for prices that include GST, and the price saves' quote answers (migration 998870). The database half is pgTAP 517.

  * the builder asks the PINNED engine (1.1.0, unchanged) for tax_mode 'inclusive' only when every line's price-list row has tax_included true; a mix is refused
    (gst_mixed, before the engine or the database is asked); every other quote is exclusive exactly as before;
  * the engine's inclusive figures are the ones pgTAP 517 expects from the database (4 x 14,000.00 at 5%: net 53,333.33, GST 2,666.67, total 56,000.00);
  * the database's SM219 is the same gst_mixed answer;
  * the customer text (renderer 1.3.0): "Prices include GST" and "GST included (r%)" for an inclusive quote, no GST line and no GST note when every rate is 0,
    the exclusive text unchanged;
  * POST /prices and /prices/quote-fields pass quotes_updated and quotes_missing through."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import pytest

from app.quotes import engine_port
from app.quotes.builder import (
    GstMixed,
    Line,
    Pick,
    Policy,
    PriceItem,
    RequirementFacts,
    build_request,
    quote_tax_mode,
)
from app.quotes.errors import GstMixedError
from app.quotes.service import INCLUSIVE_NOTE, NOTES, quote_notes
from tests.fakes import TENANT_A, auth
from tests.quotes_fakes import POLICY_ROW, QID
from tests.test_catalogue_routes import I1
from tests.test_catalogue_routes import World as CatalogueWorld
from tests.test_quotes_routes import World

AS_OF = date(2026, 10, 6)
POLICY = Policy(0, 0, None, 1800, 15, 5000, 2500, 30, 30, "half_up", 250000, "TG")


def item(pid: str, sku: str, price: int, tax: int, included: bool) -> PriceItem:
    return PriceItem(pid, sku, f"Synthetic {sku}", "piece", price, 1, tax, (), included)


def facts(*lines: tuple[int, int]) -> RequirementFacts:
    return RequirementFacts(lines=[Line(n, "kanjivaram", qty, "piece") for n, qty in lines])


# ----------------------------------------------------------------------------- the builder
def test_the_tax_mode_is_inclusive_only_when_every_line_includes_gst() -> None:
    a, b = item("p1", "ITEM-A", 1400000, 500, True), item("p2", "ITEM-B", 50000, 1800, True)
    c = item("p3", "SYN-C", 310000, 500, False)
    assert quote_tax_mode([a, b]) == "inclusive"
    assert quote_tax_mode([c]) == "exclusive"
    with pytest.raises(GstMixed):
        quote_tax_mode([a, c])


def test_an_inclusive_request_says_so_and_nothing_else_moves() -> None:
    items = {"p1": item("p1", "ITEM-A", 1400000, 500, True)}
    request = build_request(AS_OF, "new", facts((1, 4)), [Pick(1, "p1", 4, "piece")], items, POLICY)
    assert request["policy"]["tax_mode"] == "inclusive"
    exclusive = build_request(AS_OF, "new", facts((1, 4)), [Pick(1, "p1", 4, "piece")], {"p1": item("p1", "ITEM-A", 1400000, 500, False)}, POLICY)
    assert {**request, "policy": {**request["policy"], "tax_mode": "exclusive"}} == exclusive, "the tax mode is the only difference; tax_included is never sent to the engine"
    assert "tax_included" not in str(request)


def test_a_mixed_quote_is_refused_by_the_builder() -> None:
    items = {"p1": item("p1", "ITEM-A", 1400000, 500, True), "p2": item("p2", "SYN-B", 310000, 500, False)}
    with pytest.raises(GstMixed):
        build_request(AS_OF, "new", facts((1, 4), (2, 4)), [Pick(1, "p1", 4, "piece"), Pick(2, "p2", 4, "piece")], items, POLICY)


def test_an_unpicked_item_does_not_count_towards_the_mix() -> None:
    items = {"p1": item("p1", "ITEM-A", 1400000, 500, True), "p2": item("p2", "SYN-B", 310000, 500, False)}
    request = build_request(AS_OF, "new", facts((1, 4)), [Pick(1, "p1", 4, "piece")], items, POLICY)
    assert request["policy"]["tax_mode"] == "inclusive"


def test_the_engines_inclusive_figures_are_the_ones_the_database_builds() -> None:
    """pgTAP 517 G6/G7: the database's own build for 4 x 14,000.00 including 5% GST. The real engine must give the same paise."""
    items = {"p1": item("p1", "ITEM-A", 1400000, 500, True)}
    result = engine_port.run_quote(build_request(AS_OF, "new", facts((1, 4)), [Pick(1, "p1", 4, "piece")], items, POLICY))
    line = result["lines"][0]
    assert (line["line_subtotal"], line["net"], line["tax"], line["gross"]) == (5600000, 5333333, 266667, 5600000)
    assert (result["totals"]["net"], result["totals"]["item_tax"], result["totals"]["total"]) == (5333333, 266667, 5600000)


def test_an_inclusive_courier_fee_is_split_the_same_way() -> None:
    policy = Policy(0, 11800, None, 1800, 15, 5000, 2500, 30, 30, "half_up", 250000, "TG")
    items = {"p1": item("p1", "ITEM-A", 1400000, 500, True)}
    t = engine_port.run_quote(build_request(AS_OF, "new", facts((1, 4)), [Pick(1, "p1", 4, "piece")], items, policy))["totals"]
    assert (t["shipping"], t["shipping_tax"], t["shipping_gross"], t["total"]) == (10000, 1800, 11800, 5611800)


# ----------------------------------------------------------------------------- the draft route
def _inclusive(w: World, *, all_rows: bool = True, tax: int | None = None) -> None:
    w.q.items = [{**row, "tax_included": True if all_rows or n == 0 else None, **({"tax_bps": tax} if tax is not None else {})} for n, row in enumerate(w.q.items)]


def test_a_draft_of_prices_that_include_gst_is_inclusive() -> None:
    w = World()
    _inclusive(w)
    r = w.draft()
    assert r.status_code == 201, r.text
    ((_, args),) = [c for c in w.q.calls if c[0] == "create_draft"]
    assert '"tax_mode":"inclusive"' in args["p_request_text"]
    stored, lines = w.stored()
    assert all(line["gross_paise"] == line["line_subtotal_paise"] for line in lines), "the GST is inside the price"


def test_a_draft_that_mixes_prices_with_and_without_gst_is_refused_plainly() -> None:
    w = World()
    _inclusive(w, all_rows=False)
    r = w.draft()
    assert r.status_code == 422 and r.json()["error"]["code"] == "gst_mixed"
    assert r.json()["error"]["message"] == "One quote cannot mix prices with and without GST."
    assert not [c for c in w.q.calls if c[0] == "create_draft"], "nothing reaches the database"


def test_the_databases_sm219_is_the_same_answer() -> None:
    w = World()
    w.q.errors = [GstMixedError("SM219")]
    r = w.draft()
    assert r.status_code == 422 and r.json()["error"]["code"] == "gst_mixed" and "SM219" not in r.text


def test_an_exclusive_draft_is_unchanged() -> None:
    w = World()
    assert w.draft().status_code == 201
    ((_, args),) = [c for c in w.q.calls if c[0] == "create_draft"]
    assert '"tax_mode":"exclusive"' in args["p_request_text"]


# ----------------------------------------------------------------------------- the customer text
def _text(w: World) -> str:
    assert w.draft().status_code == 201
    assert w.client.post(w.url(f"/quotes/{QID}/approve"), headers=auth("a_owner")).status_code == 200
    r = w.client.get(w.url(f"/quotes/{QID}/text"), headers=auth("a_sales"))
    assert r.status_code == 200, r.text
    assert r.json()["renderer_version"] == "1.3.0"
    return str(r.json()["text"])


def test_the_text_of_an_inclusive_quote_says_the_gst_is_included() -> None:
    w = World()
    _inclusive(w)
    lines = _text(w).split("\n")
    assert "Prices include GST" in lines and "Prices exclude GST" not in lines
    assert [x for x in lines if x.startswith("GST included (12%)")] and [x for x in lines if x.startswith("GST included (5%)")]
    assert [x for x in lines if x.startswith("GST included in total: ")]
    assert not [x for x in lines if x.startswith(("GST (", "GST on ", "GST total"))], "never GST on top"
    assert "- " + INCLUSIVE_NOTE in lines and "- GST is shown separately as a line." not in lines


def test_a_quote_with_every_rate_zero_has_no_gst_line_at_all() -> None:
    w = World()
    w.q.items = [{**row, "tax_bps": 0} for row in w.q.items]
    w.q.policy_row = {**POLICY_ROW, "shipping_flat_fee_paise": 0}
    text = _text(w)
    assert "GST" not in text
    assert "- Prices are in Indian rupees (INR)." in text and "- This is a quote, not an invoice." in text


def test_an_exclusive_quote_prints_as_before() -> None:
    w = World()
    lines = _text(w).split("\n")
    assert "Prices exclude GST" in lines and "GST on shipping (18%): ₹9.00" in lines
    assert [x for x in lines if x.startswith("GST (12%)")] and [x for x in lines if x.startswith("GST total: ")]
    assert lines[-4:] == ["Notes:", *("- " + n for n in NOTES)]


@pytest.mark.parametrize(
    ("price_list", "policy", "notes"),
    [
        ([{"tax_bps": 500}], {"tax_mode": "exclusive", "shipping": {"flat_fee": 0, "tax_bps": 1800}}, list(NOTES)),
        ([{"tax_bps": 500}], {"tax_mode": "inclusive", "shipping": {"flat_fee": 0, "tax_bps": 1800}}, [NOTES[0], INCLUSIVE_NOTE, NOTES[2]]),
        ([{"tax_bps": 0}], {"tax_mode": "exclusive", "shipping": {"flat_fee": 0, "tax_bps": 1800}}, [NOTES[0], NOTES[2]]),
        ([{"tax_bps": 0}], {"tax_mode": "inclusive", "shipping": {"flat_fee": 5000, "tax_bps": 0}}, [NOTES[0], NOTES[2]]),
        ([{"tax_bps": 0}], {"tax_mode": "exclusive", "shipping": {"flat_fee": 5000, "tax_bps": 1800}}, list(NOTES)),
    ],
)
def test_the_notes_follow_the_renderers_rule(price_list: list[dict[str, Any]], policy: dict[str, Any], notes: list[str]) -> None:
    assert quote_notes({"price_list": price_list, "policy": policy}) == notes


# ----------------------------------------------------------------------------- the price saves' answers
PRICES = f"/v1/tenants/{TENANT_A.id}/prices"
FIELDS = f"/v1/tenants/{TENANT_A.id}/prices/quote-fields"
MISSING = [{"kind": "catalogue", "id": I1, "missing": ["gst_included", "min_qty"]}]


def test_a_price_save_passes_the_quote_answers_through() -> None:
    w = CatalogueWorld()
    w.db.quotes_updated, w.db.quotes_missing = True, MISSING
    r = w.client.post(PRICES, json={"request_id": str(uuid.UUID(int=5)), "items": [{"kind": "catalogue", "id": I1, "price_paise": 1300000}]}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["quotes_updated"] is True and r.json()["quotes_missing"] == MISSING


def test_a_gst_save_passes_the_quote_answers_through() -> None:
    w = CatalogueWorld()
    w.db.quotes_updated, w.db.quotes_missing = False, MISSING
    r = w.client.post(FIELDS, json={"request_id": str(uuid.UUID(int=7)), "items": [{"kind": "catalogue", "id": I1, "gst_bps": 500}]}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["quotes_updated"] is False and r.json()["quotes_missing"] == MISSING


def test_a_refused_save_updates_no_quote() -> None:
    w = CatalogueWorld()
    w.db.quotes_updated = True
    r = w.client.post(PRICES, json={"request_id": str(uuid.UUID(int=5)), "items": [{"kind": "catalogue", "id": str(uuid.UUID(int=9)), "price_paise": 1300000}]}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["quotes_updated"] is False and "quotes_missing" not in r.json()


# ----------------------------------------------------------------------------- the shop's GST answers, read
GST = f"/v1/tenants/{TENANT_A.id}/prices/gst"


def test_the_owner_or_an_admin_reads_the_shops_gst_answers_without_a_second_factor() -> None:
    for user in ("a_owner", "a_admin"):
        w = CatalogueWorld()
        r = w.client.get(GST, headers=auth(user, aal="aal1"))
        assert r.status_code == 200, (user, r.text)
        assert set(r.json()) == {"included", "extra", "none", "not_answered", "unclear", "answer"}
        assert [c[0] for c in w.db.calls] == ["prices_gst_summary"]


def test_sales_and_a_viewer_may_not_read_the_shops_gst_answers() -> None:
    for user in ("a_sales", "a_viewer"):
        w = CatalogueWorld()
        assert w.client.get(GST, headers=auth(user)).status_code == 403, user
        assert not [c for c in w.db.calls if c[0] == "prices_gst_summary"], user


def test_a_price_above_ten_lakh_carries_the_plain_sentence_and_a_reason_comes_through() -> None:
    from app.catalogue.routes import PRICE_TOO_HIGH

    w = CatalogueWorld()
    w.db.quotes_missing = [{"kind": "entry", "id": I1, "missing": ["price_too_high"]}, *MISSING]
    r = w.client.post(PRICES, json={"request_id": str(uuid.UUID(int=5)), "items": [{"kind": "catalogue", "id": I1, "price_paise": 1300000}]}, headers=auth("a_owner"))
    assert r.json()["quotes_missing"][0]["message"] == PRICE_TOO_HIGH == "Prices above Rs 10,00,000 cannot be put in a quote yet."
    assert "message" not in r.json()["quotes_missing"][1]


def test_the_shops_gst_answer_carries_the_quote_answers_and_the_preview_does_not() -> None:
    w = CatalogueWorld()
    w.db.quotes_updated, w.db.quotes_missing = True, MISSING
    body = {"preview": False, "gst_included": True, "gst_bps": 1800}
    r = w.client.post(GST, json=body, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["quotes_updated"] is True and r.json()["quotes_missing"] == MISSING
    r = w.client.post(GST, json={**body, "preview": True}, headers=auth("a_owner"))
    assert r.status_code == 200 and "quotes_updated" not in r.json()
