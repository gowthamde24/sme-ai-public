"""Items with photos for every business (25 Dec 2026, module `photo_items`): the API's own route for them, what a call, a photo request and the assistant read of them, and that a saree is read exactly as before.
The database side is pgTAP 483. Every name here is made up."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.assistant_work import prices
from app.autoreply import list_facts
from app.send_on_request import matcher
from app.telephony import fact_pack
from tests.catalogue_fakes import item_row
from tests.fakes import TENANT_A
from tests.test_catalogue_routes import I1, NEW, World

PRODUCT = {"name": "Teak sofa, 3 seats", "description": "Solid teak. Delivery in 10 days.", "price_paise": 6_500_000}
REPO = Path(__file__).resolve().parents[3]


def _product(**over: Any) -> dict[str, Any]:
    return item_row(NEW, item_kind="product", fabric=None, colours=None, zari="none", border=None, occasions=[], price_band=None, **{"name": "Teak sofa", "description": None, **over})


# ---------------------------------------------------------------------------------------------- the route
def test_a_name_is_enough_and_nothing_of_a_saree_is_said() -> None:
    w = World()
    r = w.call("PUT", f"/products/{NEW}", "a_admin", {"name": "Teak sofa"})
    assert r.status_code == 200, r.text
    sent = w.db.last("catalogue_product_save")
    assert sent["p_colours"] is None and sent["p_description"] is None and sent["p_change_price"] is False and "p_fabric" not in sent
    item = r.json()["item"]
    assert (item["item_kind"], item["fabric"], item["fabric_label"], item["colours"], item["occasions"], item["border"], item["price_text"]) == ("product", None, None, [], [], None, None)


def test_the_exact_price_and_the_description_travel_and_a_house_may_cost_crores() -> None:
    w = World()
    assert w.call("PUT", f"/products/{NEW}", "a_owner", PRODUCT).json()["item"]["description"] == PRODUCT["description"]
    assert w.db.last("catalogue_product_save")["p_price_paise"] == 6_500_000
    assert w.call("PUT", f"/products/{NEW}", "a_owner", {"name": "Villa", "price_paise": 2_500_000_000}).json()["item"]["price_text"] == "₹2,50,00,000.00"
    for bad in ({**PRODUCT, "fabric": "other"}, {**PRODUCT, "price_paise": 99}, {**PRODUCT, "price_paise": 100_000_000_001}, {**PRODUCT, "description": "x" * 501}, {"description": "no name"}, {**PRODUCT, "colours": ["pinkish"]}):
        assert w.call("PUT", f"/products/{NEW}", "a_owner", bad).status_code == 422, bad


def test_owner_and_admin_write_every_member_reads_and_a_saree_is_not_a_product() -> None:
    for user, status in (("a_owner", 200), ("a_admin", 200), ("a_sales", 403), ("a_viewer", 403), ("outsider", 404), ("b_owner", 404)):
        w = World()
        assert w.call("PUT", f"/products/{NEW}", user, PRODUCT).status_code == status, user
        assert ("catalogue_product_save" in w.db.names()) is (status == 200)
    w = World()
    w.db.items[NEW] = _product()
    assert w.call("GET", f"/products/{NEW}", "a_viewer").json()["name"] == "Teak sofa"
    assert w.call("GET", f"/products/{I1}", "a_viewer").status_code == 404
    assert w.call("PUT", f"/products/{NEW}", None, PRODUCT).status_code == 401


def test_a_saree_is_answered_and_saved_as_before() -> None:
    w = World()
    body = w.call("GET", f"/items/{I1}", "a_viewer").json()
    assert (body["item_kind"], body["description"], body["fabric"], body["fabric_label"], body["colours"]) == ("saree", None, "kanchi_pattu", "Kanchi pattu", ["maroon"])
    w.call("PUT", f"/items/{NEW}", "a_owner", {"name": "Green", "fabric": "soft_silk", "colours": ["green"], "price_band": None})
    assert w.db.names().count("catalogue_item_save") == 1 and "catalogue_product_save" not in w.db.names()
    missing: dict[str, Any]
    for missing in ({"name": "Green", "colours": ["green"], "price_band": None}, {"name": "Green", "fabric": "soft_silk", "colours": [], "price_band": None}):
        assert w.call("PUT", f"/items/{NEW}", "a_owner", missing).status_code == 422


# ---------------------------------------------------------------------------------------------- what a call and a WhatsApp reply read
NOW = datetime(2026, 12, 25, 6, 0, tzinfo=UTC)


def _lines(row: dict[str, Any], **more: Any) -> list[str]:
    return [f["text"] for f in fact_pack.build({"catalogue": [row], **more}, now=NOW).facts if f["kind"] == "catalogue"]


def test_a_call_hears_the_description_and_no_word_of_a_saree() -> None:
    row = {"kind": "product", "name": "Teak sofa", "fabric": None, "colours": ["brown"], "occasions": [], "stock": "made_to_order", "description": "Solid teak, 3 seats. Now Rs 65,000 only."}
    line = _lines(row)[0]
    assert line.startswith("Teak sofa: colours brown, ") and "About it: Solid teak, 3 seats." in line
    assert "65,000" not in line and "None" not in line, "an amount is only ever said from a price line"
    assert "About it" not in _lines({**row, "description": None})[0]


def test_a_long_description_ends_at_a_word_and_an_offer_that_is_over_says_so() -> None:
    line = _lines({"kind": "product", "name": "Teak sofa", "stock": "in_stock", "description": "strong wood " * 40})[0]
    assert line.endswith(" ...") and len(line) < 260
    over = "Free delivery until 20 December 2026."
    line = _lines({"kind": "product", "name": "Teak sofa", "stock": "in_stock", "description": over})[0]
    assert line != _lines({"kind": "product", "name": "Teak sofa", "stock": "in_stock", "description": "Free delivery."})[0].replace("Free delivery.", over), "an end that is over is marked"


def test_a_saree_line_is_the_same_as_before() -> None:
    row = {"name": "Bridal Red Kanchi", "fabric": "kanchi_pattu", "colours": ["red", "gold"], "occasions": ["wedding"], "stock": "few_left"}
    assert _lines(row) == [f"Bridal Red Kanchi: kanchi pattu, colours red, gold, for wedding, {fact_pack.STOCK['few_left']}. (no price given)"]


def test_a_whatsapp_reply_reads_the_same_line() -> None:
    raw = {"catalogue": [{"kind": "product", "name": "Teak sofa", "stock": "in_stock", "description": "Solid teak."}]}
    assert any("About it: Solid teak." in f["text"] for f in list_facts.facts_from(raw))


# ---------------------------------------------------------------------------------------------- photos on request
SOFA = {"item_id": str(uuid.uuid4()), "kind": "product", "name": "Teak sofa", "fabric": None, "colours": None, "occasions": [], "photos": ["p1", "p2"]}
BED = {**SOFA, "item_id": str(uuid.uuid4()), "name": "Rosewood bed", "photos": ["p3"]}


@pytest.mark.parametrize("text", ["please send photos of the teak sofa", "teak sofa item photo pampandi", "send me teak sofa design photos", "teak sofa ఐటమ్ ఫోటో పంపండి"])
def test_the_photos_of_the_item_a_customer_names_are_found(text: str) -> None:
    found = matcher.match_item(text, [SOFA, BED])
    assert found is not None and found.item_id == SOFA["item_id"] and found.photo_ids == ("p1", "p2")


@pytest.mark.parametrize("text", ["send photos of the teak sofa to my friend", "teak sofa photo and the price please", "send photos of items", "send photos of the teak sofa and rosewood bed"])
def test_anything_more_than_one_item_is_left_to_the_usual_reply(text: str) -> None:
    assert matcher.match_item(text, [SOFA, BED]) is None


def test_the_whole_catalogue_can_be_asked_for_in_any_business_s_word() -> None:
    assert matcher.catalogue_picks([SOFA, BED], "send me your full product catalogue").photo_ids == ("p1", "p3")   # type: ignore[union-attr]
    saree = {"item_id": "x", "name": "Banarasi Green", "fabric": "banarasi", "colours": ["green"], "occasions": [], "photos": ["p9"]}
    assert matcher.catalogue_picks([saree], "send me your full product catalogue") is None, "a saree shop's messages are read as before"


def test_every_business_type_with_photo_items_calls_them_a_word_the_photo_requests_know() -> None:
    packs = [json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "packages/packs").glob("*/pack.json")]
    own = [p for p in packs if "photo_items" in p["modules"]]
    assert len(own) == 20
    for p in own:
        words = p["labels"]["en"]
        for word in (words["word.item"], words["word.items"]):
            assert word.lower() in matcher.PRODUCT_WORDS, (p["id"], word)


# ---------------------------------------------------------------------------------------------- the assistant changes a price
def test_a_price_change_uses_the_product_s_own_route() -> None:
    item = _product(price_paise=6_500_000, description="Solid teak.")
    assert prices.put_tool(item) == "catalogue.put_product"
    assert prices.put_body(item, 7_000_000) == {"name": "Teak sofa", "description": "Solid teak.", "colours": [], "price_band": None, "stock_status": "in_stock", "active": True, "price_paise": 7_000_000}
    saree = item_row(I1)
    assert prices.put_tool(saree) == "catalogue.put_item" and set(prices.put_body(saree, 1)) == {*prices._PUT_FIELDS, "price_paise"}
    assert prices.most_paise([saree]) == prices.MAX_PAISE and prices.most_paise([item]) == prices.MAX_PRODUCT_PAISE
    assert prices.paise_of("25,00,000") is None and prices.paise_of("25,00,000", prices.MAX_PRODUCT_PAISE) == 250_000_000


def test_the_lists_call_them_items_with_photos() -> None:
    from types import SimpleNamespace

    from app.sell_lists.routes import _named_for_the_business

    def named(modules: list[str]) -> dict[str, Any]:
        out = {"lists": [{"builtin": "catalogue", "name": "Sarees (catalogue)", "columns": [{"key": "price_paise"}, {"key": "fabric"}]}]}
        packs = SimpleNamespace(workspace_pack=lambda *_: {"modules": modules})
        ctx = SimpleNamespace(principal=SimpleNamespace(token="t"), tenant=TENANT_A)
        return _named_for_the_business(out, ctx, SimpleNamespace(packs=packs))["lists"][0]   # type: ignore[arg-type, no-any-return]

    assert named(["catalogue", "photo_items"]) == {"builtin": "catalogue", "name": "Items with photos", "columns": [{"key": "price_paise"}]}
    assert named(["catalogue"]) == {"builtin": "catalogue", "name": "Sarees (catalogue)", "columns": [{"key": "price_paise"}, {"key": "fabric"}]}
