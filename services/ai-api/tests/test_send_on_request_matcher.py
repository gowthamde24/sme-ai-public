"""Which catalogue item a customer means (app/send_on_request/matcher.py) and the caption line (texts.py): one item or none, never a guess."""

# ruff: noqa: E501

from __future__ import annotations

from app.send_on_request.matcher import catalogue_picks, match_item, words
from app.send_on_request.texts import CATALOGUE, PHOTOS, caption

A = {"item_id": "a", "name": "Kanjivaram Maroon", "fabric": "kanchi_pattu", "colours": ["maroon"], "photos": ["a1", "a2"]}
B = {"item_id": "b", "name": "Banarasi Green", "fabric": "banarasi", "colours": ["green"], "photos": ["b1"]}
C = {"item_id": "c", "name": "Mysore Green", "fabric": "mysore_silk", "colours": ["green", "gold"], "photos": ["c1"]}
NONE = {"item_id": "d", "name": "Uppada Pink", "fabric": "uppada", "colours": ["pink"], "photos": []}


def test_the_words_drop_the_filler_of_a_request() -> None:
    assert words("Please send me photos of the Kanjivaram maroon saree pls") == {"kanjivaram", "maroon"}
    assert words("") == set() and words("ఫోటోలు పంపండి") == set()


def test_one_item_named_by_its_name_is_matched_and_gets_at_most_four_photos() -> None:
    m = match_item("send photos of kanjivaram maroon", [A, B, C])
    assert m is not None and (m.item_id, m.name, m.photo_ids) == ("a", "Kanjivaram Maroon", ("a1", "a2"))
    big = {**A, "photos": ["1", "2", "3", "4", "5", "6"]}
    assert match_item("kanjivaram", [big, B]) is not None and len(match_item("kanjivaram", [big, B]).photo_ids) == 4  # type: ignore[union-attr]


def test_a_colour_or_a_fabric_alone_or_a_tie_is_not_enough() -> None:
    assert match_item("send photos of the green saree", [A, B, C]) is None, "two green items"
    assert match_item("send photos of the gold saree", [A, B, C]) is None, "a colour that is in no name only names a kind, not one item"
    assert match_item("send photos of the maroon saree", [A, B, C]) is None, "a colour alone names a kind (2 Dec review: a colour that happens to sit in one item's name is not that item)"
    assert match_item("send photos of kanjivaram maroon", [A, B, C]) is not None, "the name word and its colour decide"
    assert match_item("banarasi", [A, B, C]) is not None, "the name word decides"
    assert match_item("send photos of mysore banarasi", [A, B, C]) is None, "one word of each item: a tie"
    assert match_item("send photos of the purple one", [A, B, C]) is None and match_item("photos", [A, B, C]) is None


def test_an_item_with_no_photo_or_no_id_is_never_matched() -> None:
    assert match_item("uppada pink", [NONE, A]) is None
    assert match_item("kanjivaram", [{**A, "item_id": None}]) is None


def test_the_catalogue_is_the_first_photo_of_up_to_four_items() -> None:
    m = catalogue_picks([A, B, C, NONE, {**A, "item_id": "e", "photos": ["e1"]}, {**A, "item_id": "f", "photos": ["f1"]}])
    assert m is not None and m.photo_ids == ("a1", "b1", "c1", "e1") and m.name.startswith("Kanjivaram Maroon, Banarasi Green")
    assert catalogue_picks([NONE]) is None and catalogue_picks([]) is None


def test_the_caption_is_fixed_in_four_languages_and_english_for_the_rest() -> None:
    assert caption("photos", "en", "Kanjivaram Maroon") == ("Here are the photos of Kanjivaram Maroon.", "en", "")
    line, lang, gloss = caption("photos", "te", "Kanjivaram Maroon")
    assert lang == "te" and "Kanjivaram Maroon" in line and gloss == "Here are the photos of Kanjivaram Maroon."
    assert caption("catalogue", "ta", "x")[1] == "en" and caption("photos", "hi", "x")[1] == "hi"
    for table in (PHOTOS, CATALOGUE):
        assert set(table) == {"en", "te", "hi", "kn"}
    for text in [*PHOTOS.values(), *CATALOGUE.values()]:
        assert not any(w in text.lower() for w in ("price", "rs ", "₹", "available", "stock", "book", "confirm", "promise")), text


ITEMS_REVIEW = [
    {"item_id": "lp", "name": "Lakshmi Pattu Gold", "colours": ["gold"], "photos": ["p1"]},
    {"item_id": "km", "name": "Kanjivaram Maroon", "colours": ["maroon"], "photos": ["p2"]},
    {"item_id": "rp", "name": "Rani Pink", "colours": ["pink"], "photos": ["p3"]},
    {"item_id": "bg", "name": "Banarasi Green", "colours": ["green"], "photos": ["p4"]},
    {"item_id": "ws", "name": "White Silk", "colours": ["white"], "photos": ["p5"]},
]


def test_the_2_dec_review_cases_never_pick_the_wrong_item() -> None:
    for text in ("Lakshmi here, send photos", "kanjivaram green saree photos", "send photos of green sarees", "Hi I am Rani, please send photos of green saree", "hello madam please send photos", "please send new photos", "photos of kanjivaram and banarasi"):
        assert match_item(text, ITEMS_REVIEW) is None, text
    got = match_item("send photos of kanjivaram maroon please", ITEMS_REVIEW)
    assert got is not None and got.item_id == "km"
    got = match_item("lakshmi pattu photos", ITEMS_REVIEW)
    assert got is not None and got.item_id == "lp", "two of its three name words"
    assert match_item("లక్ష్మి పట్టు ఫోటోలు పంపండి", ITEMS_REVIEW) is None, "a name in Telugu script never matches: the usual reply answers (documented)"
