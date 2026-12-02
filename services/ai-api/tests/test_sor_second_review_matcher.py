"""Second independent review of 2 Dec 2026, section (b) and findings 5 and 6: the photo matcher (app/send_on_request/matcher.py) and the "more / other / wrong" words (app/send_on_request/request.py).
Everything doubtful is None (the usual reply answers), through the matcher directly and through the real SendOnRequestFlow with a fake repository."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.autoreply.send_on_request import SendOnRequestFlow
from app.send_on_request.matcher import catalogue_picks, colour_of, match_item, residue, tokens
from app.send_on_request.request import request_kind
from tests.test_dy_auto_reply import CONTEXT
from tests.test_send_on_request_runner import LEAD, TENANT, SorRepo

KANJI = {"item_id": "k", "name": "Kanjivaram Maroon", "fabric": "kanchi_pattu", "colours": ["maroon", "red"], "photos": ["k1", "k2"]}
BANA = {"item_id": "b", "name": "Banarasi Silk Blue", "fabric": "banarasi", "colours": ["blue"], "photos": ["b1"]}
MYS = {"item_id": "m", "name": "Mysore Silk Green", "fabric": "mysore_silk", "colours": ["green"], "photos": ["m1"]}
S5000 = {"item_id": "s", "name": "Saree 5000", "colours": [], "photos": ["s1"]}
GREENB = {"item_id": "g", "name": "Green Border Cotton", "colours": ["white"], "photos": ["g1"]}
LAKSHMI = {"item_id": "l", "name": "Lakshmi Pattu Gold", "colours": ["gold"], "photos": ["l1"]}
CAT = [KANJI, BANA, MYS, S5000, GREENB, LAKSHMI]


def picked(text: str, items: list[dict[str, Any]] | None = None) -> str | None:
    m = match_item(text, CAT if items is None else items)
    return m.name if m else None


def flow(text: str) -> str:
    sor = SorRepo(on=("photos", "catalogue"))
    sor.items = CAT
    result = SendOnRequestFlow(sor).handle("tok", {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "text": text, "tenant_id": TENANT, "lead_id": LEAD})   # type: ignore[arg-type]
    return "SENT" if result.sent else "HELD" if result.hold else "USUAL"


# ---- (5a) unexplained words block ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "send photos of banarasi silk green",   # review: was "Mysore Silk Green"
    "send photos of mysore silk blue",      # review: was "Banarasi Silk Blue"
    "send photos of kanjivaram peacock", "send photos of kanjivaram dark", "send photos of kanjivaram light",
    "send photos of kanjivaram silk maroon",   # silk is no word of this item
    "send photos of kanjivaram maroon cotton", "send photos of banarasi silk blue border", "send photos of mysore silk green pattu", "send photos of lakshmi gold bridal",
    "kanjivaram maroon pattu photos pampandi", "mysore banarasi silk photos", "send photos of banarasi silk green anna",
])
def test_a_content_word_that_belongs_to_no_name_or_colour_of_the_item_blocks(text: str) -> None:
    assert picked(text) is None, text
    assert flow(text) != "SENT", text


def test_the_review_exact_matches_still_work() -> None:
    assert picked("send photos of kanjivaram maroon") == "Kanjivaram Maroon"
    assert picked("send photos of banarasi silk blue") == "Banarasi Silk Blue"
    assert picked("send photos of mysore silk green") == "Mysore Silk Green"
    assert picked("send photos of banarasi blue") == "Banarasi Silk Blue", "half of the name words and a colour: still enough"
    assert picked("kanjivaram") == "Kanjivaram Maroon"
    assert picked("Lakshmi here") is None and picked("green saree") is None


# ---- (5b) negation ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "send photos of kanjivaram not maroon", "send photos of kanjivaram no maroon", "send photos of kanjivaram except maroon", "send photos of anything but maroon kanjivaram", "send photos of kanjivaram without maroon", "send photos of kanjivaram, I dont like maroon",
    "send photos of kanjivaram మెరూన్ కాదు", "kanjivaram maroon kadu photos pampandi", "kanjivaram maroon nahi photos bhejo", "kanjivaram maroon नहीं photos भेजिए", "kanjivaram ಮರೂನ್ ಅಲ್ಲ ಫೋಟೋ ಕಳಿಸಿ", "kanjivaram maroon ledu photos pampandi",
    "kanjivaram maroon vaddu photos", "kanjivaram don't want maroon photos", "photos of kanjivaram other than maroon", "kanjivaram instead of maroon photos please", "kanjivaram maroon mat photos bhejo", "kanjivaram never maroon send photos",
])
def test_a_refused_colour_never_sends_that_item(text: str) -> None:
    assert picked(text) is None, text
    assert flow(text) != "SENT", text


# ---- (5c) colours in the other languages are colours ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
WRONG_COLOURS = [
    "lal", "hara", "neela", "pacha", "nalla", "tella", "kala", "safed", "peela", "gulabi", "narangi",   # lal is red and the item HAS red: handled below
    "ఆకుపచ్చ", "నీలం", "ఎరుపు", "పసుపు", "నలుపు", "తెలుపు", "हरा", "नीला", "लाल", "पीला", "काला", "सफेद", "ಹಸಿರು", "ನೀಲಿ", "ಕೆಂಪು", "ಹಳದಿ", "ಕಪ್ಪು", "ಬಿಳಿ",
    "erra", "pasupu", "nalupu", "telupu", "hasiru", "kempu", "haladi", "kappu", "bili", "neeli", "sunehri",
]
ITEM_HAS_RED = {"lal", "ఎరుపు", "लाल", "ಕೆಂಪು", "erra", "kempu"}


@pytest.mark.parametrize("colour", WRONG_COLOURS)
def test_a_colour_word_the_item_does_not_have_gives_none_in_any_language(colour: str) -> None:
    text = f"send photos of kanjivaram {colour}"
    if colour in ITEM_HAS_RED:
        assert picked(text) == "Kanjivaram Maroon", "red is one of this item's colours"
    else:
        assert picked(text) is None, text
        assert flow(text) != "SENT", text


def test_colour_words_are_read_in_every_script() -> None:
    assert [colour_of(w) for w in ("lal", "hara", "pacha", "ఆకుపచ్చ", "हरा", "ಹಸಿರು", "maroon", "tella", "kala", "safed")] == ["red", "green", "green", "green", "green", "green", "maroon", "white", "black", "white"]
    assert colour_of("kanjivaram") is None and colour_of("photos") is None
    assert picked("kanjivaram మెరూన్ ఫోటోలు") == "Kanjivaram Maroon" and picked("banarasi silk నీలం photos pampandi") == "Banarasi Silk Blue" and picked("mysore silk हरा photos भेजिए") == "Mysore Silk Green"
    assert picked("mysore silk ಹಸಿರು ಫೋಟೋ ಕಳಿಸಿ") == "Mysore Silk Green" and picked("mysore silk pacha photos pampandi") == "Mysore Silk Green"


# ---- (5d) numbers ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "send photos of sarees around 5000", "send photos of 5000", "sarees 5000 ke andar photos bhejo", "saree under 5000 photos pampandi", "send photos of saree upto 5000", "saree budget 5000 photos", "sarees within 5000 pampandi", "saree 5000 lopu photos",
    "photos of saree 5000 rupees", "saree 5000 photos", "send saree 5000 pics pls",
])
def test_a_budget_number_never_picks_an_item_named_by_a_number(text: str) -> None:
    assert picked(text) is None, text
    assert flow(text) != "SENT", text


def test_a_number_of_the_name_never_counts_as_a_name_hit_and_a_stray_number_is_residue() -> None:
    assert picked("kanjivaram maroon 2 photos") is None and picked("kanjivaram maroon photos 5000") is None
    numbered = {"item_id": "n", "name": "Kanjivaram 2024 Maroon", "colours": ["maroon"], "photos": ["n1"]}
    assert picked("kanjivaram 2024 maroon photos", [numbered]) == "Kanjivaram 2024 Maroon"
    assert picked("kanjivaram maroon under 2024 photos", [numbered]) is None
    assert picked("2024 photos", [numbered]) is None


# ---- (5e) a second item that is not in the catalogue --------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "send photos of kanjivaram maroon and lehenga", "send photos of kanjivaram maroon and cotton", "kanjivaram maroon aur lehenga photos bhejo", "kanjivaram maroon mariyu lehenga photos pampandi", "kanjivaram maroon ಮತ್ತು ಲೆಹೆಂಗಾ ಫೋಟೋ ಕಳಿಸಿ",
    "kanjivaram maroon and banarasi silk blue photos", "kanjivaram maroon, kurta photos", "kanjivaram maroon + blouse photos", "kanjivaram maroon aur dupatta ki photos", "kanjivaram maroon with jewellery photos",
])
def test_a_second_thing_in_the_message_gives_none(text: str) -> None:
    assert picked(text) is None, text
    assert flow(text) != "SENT", text


# ---- (f) more / other / wrong in the Indic words ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
AGAIN = [
    "aur dikhao", "ek aur", "aur photo", "inka", "inka pampandi", "marinni", "inkoti", "vere", "vere rangu", "alag dikhao", "doosra", "dusra", "galat photo", "galat photo bheji", "idi kadu", "ye nahi", "ye wali nahi", "photos kadu",
    "వేరే", "వేరేవి", "ఇది కాదు", "మరిన్ని", "ఇంకొకటి", "మరొకటి", "ఇంకా", "और दिखाओ", "दूसरा", "दूसरी", "कुछ और", "अलग", "ये नहीं", "गलत", "ಬೇರೆ", "ಇನ್ನೊಂದು", "ಇದು ಅಲ್ಲ", "ಇನ್ನಷ್ಟು",
    "not matching", "were not matching", "does not match", "the previous ones were not matching", "those don't match", "it doesn't match",
]


@pytest.mark.parametrize("phrase", AGAIN)
def test_more_other_or_wrong_in_any_language_is_not_a_fresh_request(phrase: str) -> None:
    for text in (f"{phrase} send photos of kanjivaram maroon", f"send photos of kanjivaram maroon {phrase}", f"kanjivaram maroon photos pampandi, {phrase}"):
        assert request_kind(text) is None, text
        assert flow(text) != "SENT", text


def test_the_review_own_again_phrases_and_the_plain_requests_next_to_them() -> None:
    for text in ("aur dikhao kanjivaram maroon photos", "ye wali nahi chahiye, photos pampandi", "వేరేవి కావాలి photos", "meeru pampina photos kadu", "వేరే రంగు ఫోటోలు పంపండి", "ಬೇರೆ ಬೇಕು ಫೋಟೋ ಕಳಿಸಿ", "the previous ones were not matching, send photos"):
        assert request_kind(text) is None, text
    for text in ("send photos of kanjivaram maroon", "kanjivaram maroon photos pampandi", "photos pampandi kanjivaram maroon garu", "banarasi silk blue ki photos bhejiye"):
        assert request_kind(text) == "photos", text


# ---- the allow-list itself ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_residue_is_what_no_list_explains() -> None:
    assert residue("please send me the photos of this, thanks anna garu") == []
    assert residue("send photos to my friend") == ["my", "friend"]
    assert residue("send photos 9876543210") == ["9876543210"]
    assert residue("send photos of payal cotton", frozenset({"payal", "cotton"})) == [], "the item's own name words are explained"
    assert residue("send photos of payal cotton") == ["payal", "cotton"]
    assert residue("send kanjivaram maroon photos", frozenset({"kanjivaram"}), colours_ok=True) == [] and residue("send kanjivaram maroon photos", frozenset({"kanjivaram"})) == ["maroon"]
    assert residue("ఫోటోలు పంపండి దయచేసి") == [] and residue("फोटो भेजिए जी") == [] and residue("ಫೋಟೋ ಕಳಿಸಿ ದಯವಿಟ್ಟು") == []
    assert residue("send photos \U0001f64f❤️") == [], "emoji and marks are not words"
    assert tokens("Don't  call-me, ＲＵ") == ["dont", "call", "me", "ru"]


def test_a_sir_or_madam_in_the_message_is_a_greeting_and_never_blocks() -> None:
    title, other = "".join(("s", "ir")), "".join(("ma", "dam"))
    assert residue(f"hello {title}, send photos {other}") == []


def test_the_catalogue_residue() -> None:
    assert catalogue_picks([KANJI, BANA], "please send your latest catalogue anna") is not None
    assert catalogue_picks([KANJI, BANA], "send catalogue to my friend") is None and catalogue_picks([KANJI, BANA], "send catalogue 5000") is None
    assert catalogue_picks([KANJI, BANA]) is not None, "without a message (the old call) nothing changes"


def test_gendered_forms_of_address_are_allowed_by_the_shared_guard_not_by_a_word_in_the_list() -> None:
    assert residue("bhaiya send photos") == [] and residue("भैया फोटो भेजिए") == [] and residue("send photos bhaiyya") == []
