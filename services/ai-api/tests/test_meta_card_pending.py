"""The Facebook card counts the leads that are on their way (3 Dec 2026): it never says 'Waiting for the first lead' while one is being read. No network."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import UTC, datetime

from app.lead_sources import cards
from app.lead_sources.models import Card

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
ON = cards.Available(meta=True)
CONNECTED = {"status": "connected", "page_id": "100", "page_name": "Invented Page", "problem": None, "signin": False, "source_status": "active", "waiting": 0, "failed": 0, "connected_at": "2026-12-01T16:47:27+00:00", "last_lead_at": None}
SOURCES = [{"kind": "meta_lead_ads", "status": "active"}]


def meta_card(**state: object) -> dict[str, object]:
    built = cards.build_cards(SOURCES, {}, ON, now=NOW, meta_state={**CONNECTED, **state})
    return next(c for c in built if c["kind"] == "meta")


def test_with_nothing_on_the_way_the_card_still_waits_for_the_first_lead() -> None:
    card = meta_card()
    assert card["detail"] == "Waiting for the first lead" and card["state"] == "waiting" and card["pending_count"] == 0


def test_one_lead_on_the_way_is_said_so_and_the_state_is_not_waiting() -> None:
    card = meta_card(waiting=1)
    assert card["detail"] == "1 lead on the way" and card["state"] == "connected" and card["pending_count"] == 1
    assert card["text"]["detail"] == {"code": "detail.leads_on_the_way", "params": {"n": 1}}   # type: ignore[index]


def test_three_on_the_way_and_the_card_fits_its_strict_model() -> None:
    card = meta_card(waiting=3)
    assert card["detail"] == "3 leads on the way" and card["text"]["detail"]["params"] == {"n": 3}   # type: ignore[index]
    Card.model_validate(card)


def test_a_card_that_needs_a_look_still_carries_the_count_and_the_other_cards_say_zero() -> None:
    sick = meta_card(waiting=2, failed=1)
    assert sick["status"] == "needs_attention" and sick["pending_count"] == 2
    built = cards.build_cards(SOURCES, {}, ON, now=NOW, meta_state={**CONNECTED, "waiting": 2})
    assert all(c["pending_count"] == 0 for c in built if c["kind"] != "meta")
    for c in built:
        Card.model_validate(c)
