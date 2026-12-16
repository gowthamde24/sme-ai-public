"""The setup, secure-box and "can't do" cards speak the language of the chat (app/assistant_work/setup_words.py)."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid

import pytest

from app.assistant_work import setups
from app.assistant_work.setup_words import PARTS, SENTENCES, localize_card, screen_label

LANGS = ("te", "hi", "kn")


def test_every_fixed_sentence_of_the_setup_cards_has_all_three_translations() -> None:
    fixed = [*setups.TITLES.values(), *(s for steps in setups.STEPS.values() for s in steps), *(p["name"] for p in setups.PORTALS), *(s for p in setups.PORTALS for s in p["steps"])]
    fixed += ["Copy your lead address below and set it as the lead e-mail in your portal account.", "Then press 'Check' after the next lead e-mail.", "Your lead address", "Gmail's confirmation code",
              "The form code", "The form link (no website needed)", "For your developer: the webhook address", "Your IndiaMART CRM key", "your own IndiaMART key",
              "IndiaMART Lead Manager -> Settings -> CRM key (Import/Export Leads)"]
    missing = [s for s in fixed if s not in SENTENCES and s not in setups.PORTAL_NAMES_AS_IS]
    assert missing == [], "a sentence of a setup card has no translation"
    for row in SENTENCES.values():
        assert all(row.get(lang, "").strip() for lang in LANGS)


def test_every_screen_a_card_links_to_has_a_name_in_each_language() -> None:
    labels = {s["label"] for s in setups.SCREENS.values()} | {"Plans", "Settings -> Data", "Privacy", "About my business", "Catalogue", "Enquiries", "Orders", "Follow-ups", "Lead Desk"}
    for label in labels:
        for part in label.split(" -> "):
            assert part in PARTS, part
    assert screen_label("Settings -> Members", "te") == "సెట్టింగ్స్ -> సభ్యులు" and screen_label("Settings -> Members", "en") == "Settings -> Members"


def test_the_team_card_says_what_the_team_screen_does_a_one_time_code_and_not_an_invitation_e_mail() -> None:
    """16 Dec 2026: invitations are a one-time code the Owner hands over; there is no invitation e-mail and no /settings/members screen (the Team screen is /team)."""
    card = setups.card(uuid.UUID(int=1), "team_invite")
    assert card["screen"] == {"label": "Team", "href": "/team"}
    text = " ".join(card["steps"]).lower()
    assert "one-time code" in text and "invitation code" in text and "e-mail" not in text and "settings" not in text
    for language, word in (("te", "కోడ్"), ("hi", "कोड"), ("kn", "ಕೋಡ್")):
        got = localize_card(setups.card(uuid.UUID(int=1), "team_invite"), language)
        assert got is not None and all(step != english for step, english in zip(got["steps"], card["steps"], strict=True)), language
        assert word in " ".join(got["steps"]) and "ఇ-మెయిల్" not in " ".join(got["steps"]) and "ई-मेल" not in " ".join(got["steps"]) and "ಇ-ಮೇಲ್" not in " ".join(got["steps"]), language


def test_a_setup_card_is_translated_and_what_the_person_s_data_made_is_not() -> None:
    tenant = uuid.UUID(int=1)
    steps = ["Copy your lead address below and set it as the lead e-mail in your portal account.", "Forward to x@y.test (this one is made from the workspace)", "Then press 'Check' after the next lead e-mail."]
    card = setups.card(tenant, "email_forward", copy=[{"label": "Your lead address", "value": "leads-abc@in.stack19.test", "code": False}], portals=setups.PORTALS, test="send_test_mail", steps=steps)
    got = localize_card(card, "hi")
    assert got is not None and got["title"] == "पोर्टल की लीड ई-मेल यहाँ पाएँ" and got["steps"][1] == steps[1], "a sentence made from the workspace stays as it is"
    assert got["steps"][0].startswith("नीचे अपना लीड पता") and got["copy"][0]["value"] == "leads-abc@in.stack19.test" and got["copy"][0]["label"] == "आपका लीड पता"
    assert got["screen"]["label"] == "लीड के स्रोत" and got["portals"][0]["name"] == "JustDial" and got["portals"][1]["name"] == "IndiaMART ई-मेल"


@pytest.mark.parametrize("language", ["en", "ta", "xx"])
def test_english_and_other_languages_are_left_alone(language: str) -> None:
    card = setups.card(uuid.UUID(int=1), "team_invite")
    before = repr(card)
    assert repr(localize_card(card, language)) == before


def test_a_secret_card_and_a_cant_do_card_are_translated() -> None:
    secret = {"kind": "secret", "title": "Your IndiaMART CRM key", "hint": "IndiaMART Lead Manager -> Settings -> CRM key (Import/Export Leads)", "screen": None}
    got = localize_card(dict(secret), "te")
    assert got is not None and got["title"] == "మీ IndiaMART CRM కీ" and "సెట్టింగ్స్" in got["hint"]
    cant = {"kind": "cant_do", "reason": "not_yet", "what": "your own IndiaMART key", "screen": {"label": "Lead sources", "href": "/lead-sources"}}
    out = localize_card(cant, "kn")
    assert out is not None and out["what"] == "ನಿಮ್ಮದೇ IndiaMART ಕೀ" and out["screen"]["href"] == "/lead-sources" and out["screen"]["label"] == "ಲೀಡ್ ಮೂಲಗಳು"


def test_the_telugu_is_spoken_not_bookish() -> None:
    bookish = ("సంప్రదించ", "ప్రారంభించ", "నిర్వహించ", "పొందండి")
    for row in SENTENCES.values():
        assert not any(w in row["te"] for w in bookish), row["te"]
    assert not any(re.search(r"[A-Za-z]{25,}", row["te"]) for row in SENTENCES.values())
