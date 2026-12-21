"""Every offer idea of every business type gets a message that fits it (C2 on staging, 21 Dec 2026: a property dealer got the saree shop's "new collection")."""

# ruff: noqa: E501

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.jobs import packdata, plans
from app.packs.registry import default_directory
from app.whatsapp import first_templates

_FOUND = default_directory()
assert _FOUND is not None
ROOT: Path = _FOUND
IDEAS = [(p.name, t) for p in sorted(ROOT.iterdir()) if (p / "jobs.json").is_file() for pack in [packdata.for_pack(p.name, ROOT)] if pack is not None for t in pack.templates if t.kind == "offers"]
READY = {(d["name"], d["language"]) for d in first_templates.drafts()}


@pytest.mark.parametrize(("pack", "idea"), IDEAS, ids=[f"{p}-{t.id}" for p, t in IDEAS])
def test_every_offer_idea_has_a_ready_message_and_a_word_that_is_allowed(pack: str, idea: Any) -> None:
    name, word = plans.offer_message(idea)
    assert (name, "en") in READY and (name, "te") in READY
    assert first_templates.offer_label_problem(word) is None
    if idea.season != "none" and name == "festival_offer":
        assert idea.id == "festival_collection"   # "our festive collection is ready" is said only where the idea is a collection
    assert first_templates.offer_label_problem(plans._offer_label(cast(Any, SimpleNamespace(template=idea)))) is None


@pytest.mark.parametrize(("pack", "idea", "name"), [("real_estate", "new_listing_alert", "new_listing_alert"), ("real_estate", "open_house_invite", "event_invite"), ("coaching", "new_batch_starting", "new_batch_announcement"),   # pack-id-ok: the ideas of real packs
                                                    ("education", "admissions_open_message", "admissions_open"), ("gym", "new_year_start", "festival_greeting"), ("dental", "festival_greeting", "festival_greeting"),   # pack-id-ok
                                                    ("textiles", "festival_collection", "festival_offer"), ("textiles", "new_collection_arrived", "new_collection_offer")])   # pack-id-ok
def test_the_message_is_about_the_idea(pack: str, idea: str, name: str) -> None:
    found = next(t for p, t in IDEAS if p == pack and t.id == idea)
    assert plans.offer_message(found)[0] == name


def test_a_plain_sentence_with_no_idea_behind_it_keeps_the_general_message() -> None:
    assert plans.offer_message(None) == ("new_collection_offer", "New arrivals")


def test_an_unclear_card_names_no_team_member() -> None:
    assert plans.unclear()["kind"] is None


def test_no_idea_promises_to_ask_customers_to_visit_and_the_reminder_stays() -> None:
    from app.jobs import templates

    shown = 0
    for p in sorted(ROOT.iterdir()):
        pack = packdata.for_pack(p.name, ROOT) if (p / "jobs.json").is_file() else None
        if pack is None:
            continue
        visits = [t for t in templates.pack_jobs_out(pack, get_paid=False).templates if t.kind == "store_visits"]
        assert all(t.ask["en"].startswith("Remind ") for t in visits), p.name
        shown += len(visits)
    assert shown >= 50
