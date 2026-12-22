"""The connector, lead-source and chat-channel guides speak the language of the person (app/connector_words.py)."""

# ruff: noqa: E501

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.connector_words import SENTENCES, localize
from app.crm_push.registry import EVENT_WORDS, FIELD_WORDS, build_registry, describe
from app.lead_sources import guides
from app.lead_sources.service import GMAIL_GUIDE, MAIL_STEPS
from app.notify_out import vendors

DATA = Path(__file__).resolve().parents[1] / "app" / "lead_sources" / "data"

# product and tool names, examples and the other tool's own field words stay as they are (a tool shows its own screens in English)
AS_IS_WORDS = {"Name", "Email", "Phone", "Mobile", "Mobile phone", "First name", "Last name", "Lead status", "Company", "Lead source", "Description", "Source", "Project", "Job title", "Mobile number", "Comments",
               "Result", "Summary", "Details", "Duration (seconds)", "Call", "Event", "Stack19 ref", "Leads", "Phone number"}


def _missing(texts: list[str]) -> list[str]:
    return sorted({t for t in texts if t not in SENTENCES and t not in AS_IS_WORDS})


def _is_sentence(text: str) -> bool:
    return len(text.split()) >= 3 and not text.startswith(("http", "api-in", "app.", "mycompany", "appXXX", "0123"))


def test_every_sentence_of_the_connector_cards_has_a_translation() -> None:
    texts: list[str] = []
    for adapter in build_registry(None).values():
        card = describe(adapter, None, pull=True)
        for item in [*card["credentials"], *card["settings"], *(card.get("shared", {}).get("credentials") or [])]:
            texts += [item["label"], item["help"]]
        texts += [*card["setup_steps"], *(card.get("shared", {}).get("setup_steps") or [])]
        texts += [card["needs_setup"]] if isinstance(card.get("needs_setup"), str) else []
        texts += [f["label"] for f in card["our_fields"]]
    texts += [*EVENT_WORDS.values(), *FIELD_WORDS.values()]
    gone = _missing([t for t in texts if t and (_is_sentence(t) or t in FIELD_WORDS.values())])
    assert gone == [], gone


def test_every_sentence_of_the_lead_source_guides_and_portals_has_a_translation() -> None:
    texts = [*MAIL_STEPS, *GMAIL_GUIDE, guides.consent_note()]
    for guide in json.loads((DATA / "guides.json").read_text())["guides"]:
        texts += guide["steps"]
    for portal in json.loads((DATA / "portals.json").read_text())["portals"]:
        texts += [portal["state"], *portal.get("ways", []), *portal.get("steps", [])]
    assert _missing([t for t in texts if isinstance(t, str)]) == []


def test_every_hint_and_refusal_of_the_chat_channels_has_a_translation() -> None:
    texts = [f[k] for fields in vendors.CARD_FIELDS.values() for f in fields for k in ("label", "hint")] + list(vendors.REFUSALS.values())
    assert _missing(texts) == []


def test_all_three_languages_are_filled_and_keep_the_parts_a_program_reads() -> None:
    for english, row in SENTENCES.items():
        assert len(row) == 3 and all(t.strip() for t in row), english
        for token in ("{ADDRESS}", "https://hooks.slack.com/services/", "@BotFather", "@channelname", "123456789:ABC..."):
            if token in english:
                assert all(token in t for t in row), (token, english)


def test_localize_swaps_sentences_and_leaves_names_ids_and_examples() -> None:
    answer: dict[str, Any] = {"guides": [{"id": "zoho_crm", "name": "Zoho CRM", "steps": ["Test it with a sample lead.", "A sentence nobody translated."], "sample": {"name": "Ravi Kumar"}}], "note": "x"}
    got = localize(answer, "hi")
    assert got["guides"][0]["steps"] == ["एक नमूना लीड से इसे टेस्ट करें।", "A sentence nobody translated."]
    assert got["guides"][0]["id"] == "zoho_crm" and got["guides"][0]["name"] == "Zoho CRM" and got["guides"][0]["sample"] == {"name": "Ravi Kumar"}
    assert localize(answer, "en") is answer and localize(answer, "ta") is answer


def test_the_telugu_is_spoken_not_bookish() -> None:
    bookish = ("సంప్రదించ", "ప్రారంభించ", "నిర్వహించ")
    assert not [row[0] for row in SENTENCES.values() if any(w in row[0] for w in bookish)]


def test_the_sign_in_steps_shown_once_a_sign_in_is_configured_are_translated_too() -> None:
    from app.crm_push.adapters.hubspot import HubSpot
    from app.crm_push.adapters.pipedrive import Pipedrive
    for adapter in (HubSpot("id", "secret"), Pipedrive("id", "secret")):
        assert _missing(describe(adapter, None)["setup_steps"]) == []
