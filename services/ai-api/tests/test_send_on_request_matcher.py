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
    assert match_item("send photos of the maroon saree", [A, B, C]) is not None, "maroon is in one item's NAME"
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
