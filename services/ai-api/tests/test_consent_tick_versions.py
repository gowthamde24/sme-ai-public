"""The word stored for a source's consent tick is the version of the sentence the web showed next to it (app/lead_sources/consent_tick.py). Since 28 Dec 2026 four cards have a sentence of their own."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.lead_sources import cards, consent_tick
from app.lead_sources.service import LeadSourcesService

TENANT = uuid.UUID(int=1)
APP_JSON = Path(__file__).resolve().parents[3] / "apps/web/i18n/strings/app.json"
PATTERN = re.compile(r"^[a-z0-9._-]{1,32}$")   # lead_sources.consent_text_version's check and lead_source_consent_tick's


@pytest.mark.parametrize(
    ("card", "word"),
    [
        ("website", "lead-tick-1"),
        ("meta", "lead-tick-1"),
        ("google_ads", "lead-tick-google-1"),
        ("missed_calls", "lead-tick-missed-1"),
        ("indiamart", "lead-tick-indiamart-1"),
        ("email_forward", "lead-tick-portal-1"),
        ("sheets", "lead-tick-1"),   # every card not named keeps the first sentence
        ("no_such_card", "lead-tick-1"),
    ],
)
def test_each_card_stores_the_word_of_its_own_sentence(card: str, word: str) -> None:
    assert consent_tick.text_version(card) == word


def test_every_word_fits_the_database_and_has_its_sentence() -> None:
    for card in (*cards.ORDER, "no_such_card"):
        word = consent_tick.text_version(card)
        assert PATTERN.match(word), word
        assert word in consent_tick.SENTENCES, f"{card}: {word} has no sentence"
    assert all(PATTERN.match(w) for w in consent_tick.SENTENCES)
    assert len({key for key, _ in consent_tick.SENTENCES.values()}) == len(consent_tick.SENTENCES), "one web key per word"


def test_no_sentence_promises_automatic_calls() -> None:
    for _, sentence in consent_tick.SENTENCES.values():
        assert not re.search(r"\bautomatic|\bwe will call|\bwill be called|\bcall them for you", sentence, re.I), sentence


def test_the_web_shows_exactly_the_sentence_of_each_word() -> None:
    """The web's sentence (apps/web/i18n/strings/app.json, English) and the API's word must change together: a new sentence is a new word. A key that the web does not have yet is reported, not guessed."""
    strings: dict[str, Any] = json.loads(APP_JSON.read_text(encoding="utf-8"))
    missing = []
    for word, (key, sentence) in consent_tick.SENTENCES.items():
        if key not in strings:
            missing.append(key)
            continue
        assert strings[key]["en"] == sentence, f"{key} changed in the web: give it a new version word ({word} is the old sentence)"
    assert "jobs.trust.consent" not in missing, "the first sentence is on main"
    if missing:
        pytest.skip(f"the web does not have these sentences yet (C2's branch): {', '.join(missing)}")


def test_the_service_stores_the_cards_word_on_its_sources() -> None:
    ticks: list[tuple[list[str], str]] = []

    def tick(token: str, tenant: uuid.UUID, kinds: list[str], version: str) -> dict[str, Any]:
        ticks.append((kinds, version))
        return {}

    repo = SimpleNamespace(consent_tick=tick)
    me = SimpleNamespace(repo=repo)
    for card in ("website", "google_ads", "missed_calls", "indiamart", "email_forward"):
        LeadSourcesService.consent_tick(me, "tok", TENANT, card)  # type: ignore[arg-type]
    assert ticks == [
        (["website_form", "webhook"], "lead-tick-1"),
        (["google_ads"], "lead-tick-google-1"),
        (["missed_calls"], "lead-tick-missed-1"),
        (["indiamart"], "lead-tick-indiamart-1"),
        (["email_forward"], "lead-tick-portal-1"),
    ]
