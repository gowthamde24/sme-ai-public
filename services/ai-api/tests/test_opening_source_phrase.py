"""The default opening of an enquiry call says where the enquiry was sent (Release C, 16 Dec 2026): app/opening/source_phrase.py and render.compose_opening(source_tag=...)."""

# ruff: noqa: E501

from __future__ import annotations

import re

from app.opening import render
from app.opening.source_phrase import PHRASES, PLACE_OF_TAG, phrase_for

OFFER_WORDS = re.compile(r"\b(price|prices|discount|offer|offers|scheme|free|sale|deal|cheap|cashback|limited|only today|buy now)\b|ఆఫర్|డిస్కౌంట్|ఉచిత|ఫ్రీ|ऑफ़र|ऑफर|डिस्काउंट|छूट|मुफ़्त|मुफ्त|ಆಫರ್|ಡಿಸ್ಕೌಂಟ್|ಉಚಿತ", re.IGNORECASE)


def test_every_phrase_names_the_place_and_carries_no_offer_wording() -> None:
    """An enquiry call is about the enquiry only: no price, discount, offer or scheme (a separate call with a separate consent)."""
    assert set(PLACE_OF_TAG.values()) == set(PHRASES["en"])
    for language, by_place in PHRASES.items():
        assert set(by_place) == set(PHRASES["en"]), f"{language} misses a place"
        for place, text in by_place.items():
            assert not OFFER_WORDS.search(text), (language, place, text)
            assert "{" not in text and 10 <= len(text) <= 300, (language, place)


def test_the_default_line_says_where_the_enquiry_was_sent_and_keeps_the_ai_mention() -> None:
    line = render.compose_opening("en", owner_line=None, mention_ai=True, assistant=None, business="Neelambari Silks", source_tag="website_form")
    assert line == "Hello, this is the AI assistant of Neelambari Silks. I'm calling about the enquiry you sent on our website. Is this a good time to talk?"
    fb = render.compose_opening("te", owner_line=None, mention_ai=True, assistant=None, business="Neelambari", source_tag="meta_lead_ads")
    assert "Facebook form" in fb and "AI assistant" in fb
    named = render.compose_opening("en", owner_line=None, mention_ai=False, assistant="Meera", business="Neelambari", source_tag="indiamart")
    assert named.startswith("Hello, this is Meera from Neelambari.") and "IndiaMART" in named


def test_a_source_without_a_phrase_or_a_language_without_one_keeps_the_plain_line() -> None:
    plain = render.compose_opening("en", owner_line=None, mention_ai=True, assistant=None, business="Shop")
    for tag in (None, "google_sheet", "csv_import", "typed", "some_new_portal"):
        assert render.compose_opening("en", owner_line=None, mention_ai=True, assistant=None, business="Shop", source_tag=tag) == plain
    assert phrase_for("ta", "website_form") is None
    assert render.compose_opening("ta", owner_line=None, mention_ai=True, assistant=None, business="Shop", source_tag="website_form") == render.compose_opening("ta", owner_line=None, mention_ai=True, assistant=None, business="Shop")


def test_the_owners_own_line_is_never_changed_by_the_source() -> None:
    mine = "Hi {customer}, {business} here about what you asked."
    a = render.compose_opening("en", owner_line=mine, mention_ai=False, assistant=None, business="Shop", customer="Ravi")
    assert a == render.compose_opening("en", owner_line=mine, mention_ai=False, assistant=None, business="Shop", customer="Ravi", source_tag="website_form")
