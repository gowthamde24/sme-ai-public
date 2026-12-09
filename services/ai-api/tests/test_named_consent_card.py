"""NAMED_CONSENT_NEEDS_CARD (off by default): a named person with no consent on record gets the card, whose words say what a yes records; nothing is done at once (app/tasks/planner.py, app/turns/act.py)."""

# ruff: noqa: E501

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.tasks.planner import build_plan
from app.turns import act, words
from tests.test_dr_tasks import draft
from tests.test_named_call import _person, _Source


def planned(consent: str, *, on: bool, channel: str = "call") -> Any:
    return build_plan(draft(selectors=[{"name": "Ravi Kumar"}], channel=channel), source=_Source([_person(1, "Ravi Kumar", consent)]), language="en", provided=None, school=False,
                      instruction="call Ravi Kumar" if channel == "call" else "send Ravi Kumar: hello", confirm_new_consent=on)


def at_once(notes: list[str]) -> bool:
    plan = SimpleNamespace(contacts_total=1, consent=SimpleNamespace(owner_named=True), audience=SimpleNamespace(kind="one"), needs_second_confirm=False, channel="call", questions=[], note_codes=notes)
    return act.eligible(SimpleNamespace(status="planned", plan=plan, template="custom"))  # type: ignore[arg-type]


@pytest.mark.parametrize("consent,on,channel,asks", [("unknown", False, "call", False), ("unknown", True, "call", True), ("granted", True, "call", False), ("unknown", True, "whatsapp", True)])
def test_the_card_is_asked_for_only_when_the_setting_is_on_and_nothing_is_on_record(consent: str, on: bool, channel: str, asks: bool) -> None:
    got = planned(consent, on=on, channel=channel)
    assert got.plan is not None, got
    notes = list(got.plan.get("notes") or [])
    assert ("consent_to_confirm" in notes) is asks
    assert at_once(notes) is (not asks)
    if asks:
        assert notes[0] == "consent_to_confirm", "the card shows its first notes: this one is first"


def test_a_person_who_said_stop_is_never_offered_a_card_to_say_yes_to() -> None:
    got = planned("withdrawn", on=True)
    assert got.plan is None or "consent_to_confirm" not in (got.plan.get("notes") or [])


def test_the_words_exist_in_the_four_languages() -> None:
    from app.tasks.service import NOTES_TEXT

    assert "records that they agreed" in NOTES_TEXT["consent_to_confirm"]
    for language in ("te", "hi", "kn"):
        assert words.NOTE[language]["consent_to_confirm"] and "consent" in words.NOTE[language]["consent_to_confirm"]
