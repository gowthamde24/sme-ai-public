# ruff: noqa: E501
"""The percent guard (owner, 9 Dec 2026): a percent figure the owner never wrote is never said or sent. Pure module, the spoken-line guard on a call, the fact pack's allowed figures, and a WhatsApp reply held for the Owner."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app import percent_guard as pg
from app.autoreply.drafter import Draft
from app.autoreply.runner import AutoReplyRunner
from app.talk_training.guard import SAFE, GuardedTts
from app.telephony import fact_pack


@pytest.mark.parametrize(
    ("text", "figures"),
    [
        ("about 10 to 15 percent discount", {"10", "15"}),
        ("10-15% off", {"10", "15"}),
        ("డిస్కౌంట్ 10 నుండి 15 శాతం వరకు", {"10", "15"}),
        ("౧౦ శాతం", {"10"}),                       # a Telugu numeral
        ("ten percent off", {"10"}),
        ("twenty five percent", {"25"}),
        ("12.50%", {"12.5"}),
        ("20 %", {"20"}),
        ("We are open 9 to 7", set()),
        ("Rs 500 only", set()),
        ("", set()),
    ],
)
def test_the_figures_next_to_a_percent_word_in_every_script(text: str, figures: set[str]) -> None:
    assert pg.percent_figures(text) == figures


def test_only_figures_the_owner_wrote_are_allowed() -> None:
    allowed = pg.allowed_from(["The owner may give about 10 to 15 percent discount in the shop.", "Hours 9 to 7"])
    assert allowed == {"10", "15"}
    assert pg.violations("The owner may give about 10 to 15 percent in the shop.", allowed) == []
    assert pg.violations("We can do 20 percent for you.", allowed) == ["20"]
    assert pg.violations("10 percent and 30 percent", allowed) == ["30"]
    assert pg.violations("No figure here, 500 rupees.", allowed) == []
    assert pg.violations("any 5% talk", frozenset()) == ["5"]   # no owner text with a percent: every percent figure is refused


class Inner:
    def __init__(self) -> None:
        self.said: list[str] = []
        self.sample_rate = 24000

    def stream(self, text: str, language: str, *a: Any, **k: Any) -> AsyncIterator[bytes]:
        self.said.append(text)

        async def gen() -> AsyncIterator[bytes]:
            yield b""

        return gen()


def test_a_call_never_says_a_percent_the_owner_did_not_write() -> None:
    inner = Inner()
    voice = GuardedTts(inner, [], allowed_percents=frozenset({"10", "15"}))
    voice.stream("The owner may give about 10 to 15 percent in the shop.", "en")
    voice.stream("We can give you 25 percent off today.", "en")
    voice.stream("మీకు 30 శాతం డిస్కౌంట్ ఇస్తాం.", "te")
    voice.stream("We are open from 9 to 7.", "en")
    assert inner.said == ["The owner may give about 10 to 15 percent in the shop.", SAFE["en"], SAFE["te"], "We are open from 9 to 7."]
    assert voice.percents_blocked == 2


def test_with_the_guard_off_nothing_changes() -> None:
    inner = Inner()
    GuardedTts(inner, [], allowed_percents=None).stream("We can give you 25 percent off.", "en")
    assert inner.said == ["We can give you 25 percent off."]


def test_the_fact_pack_allows_the_figures_of_the_notes_and_the_faq_answers_only() -> None:
    pack = fact_pack.build({"notes": "Discounts: the owner may give about 10 to 15 percent in the shop.", "faqs": [{"q": "Is there a discount?", "a": "Up to 12 percent on big orders."}], "catalogue": [{"name": "Silk", "fabric": "x", "description": "a 40 percent cotton blend"}]})
    assert pack.allowed_percents == frozenset({"10", "15", "12"})   # a catalogue description is not the owner's promise
    assert fact_pack.build({}).allowed_percents == frozenset()


# ---- WhatsApp: a reply with an unwritten figure is held for the Owner
class Repo:
    def __init__(self, facts: list[dict[str, str]]) -> None:
        self.facts = facts
        self.submitted: list[tuple[str, bool]] = []

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return [{"enquiry_id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()), "lead_id": str(uuid.uuid4()), "text": "What are your hours?", "facts": self.facts, "business": "Shop"}]

    def notes(self, token: str, tenant_id: uuid.UUID) -> str:
        return ""

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
        self.submitted.append((text, hold))
        return {"outcome": "submitted", "message": {"status": "needs_approval" if hold else "queued"}}

    def skip(self, *a: Any) -> dict[str, Any]:
        return {"outcome": "skipped"}

    def note(self, *a: Any) -> dict[str, Any]:
        return {}


class Drafter:
    def __init__(self, text: str) -> None:
        self.text = text

    def draft(self, item: dict[str, Any]) -> Draft:
        return Draft(text=self.text, language="en", gloss_en="", confidence=0.9, wants_person=False)


@pytest.mark.parametrize(("reply", "held"), [("The owner may give about 10 to 15 percent in the shop.", False), ("Sure, 20 percent for you.", True)])
def test_a_whatsapp_reply_with_a_figure_nobody_wrote_waits_for_the_owner(reply: str, held: bool) -> None:
    repo = Repo([{"kind": "notes", "text": "The owner may give about 10 to 15 percent discount in the shop."}])
    runner = AutoReplyRunner(repo, Drafter(reply), percent_guard=True)
    result = runner.run("tok")
    assert repo.submitted[0][1] is held and (result.held, result.answered) == ((1, 0) if held else (0, 1))


def test_the_whatsapp_guard_is_off_unless_switched_on() -> None:
    repo = Repo([])
    result = AutoReplyRunner(repo, Drafter("Sure, 20 percent for you."), percent_guard=False).run("tok")
    assert repo.submitted[0][1] is False and result.answered == 1
