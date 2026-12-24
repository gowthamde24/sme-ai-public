# ruff: noqa: E501
"""The automatic WhatsApp reply reads the catalogue and the owner's lists as facts (AUTO_REPLY_LISTS, 9 Dec 2026): names, categories, availability, never a price."""

from __future__ import annotations

import uuid
from typing import Any

from app.autoreply import list_facts
from app.autoreply.drafter import Draft
from app.autoreply.runner import AutoReplyRunner
from app.tenancy.repository import RepositoryError

PACK: dict[str, Any] = {
    "hours": {"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}},
    "prices": [{"name": "Kanchi Pattu saree", "unit": "piece", "paise": 125000, "moq": 1, "tax_bps": 0}],
    "catalogue": [{"name": "Bridal Red Kanchi", "fabric": "kanchi_pattu", "colours": ["red"], "occasions": ["wedding"], "stock": "few_left"}],
    "items": [{"name": "Sunrise Heights 3 BHK", "category": "Apartment", "availability": "Available", "description": "Third floor, Rs 85,00,000 negotiable"}],
    "faqs": [{"q": "Do you deliver?", "a": "Yes, delivery Rs 150 within two days."}],
    "notes": "Closed on Sundays.",
}


def test_only_names_and_availability_travel_and_never_a_price() -> None:
    lines = list_facts.facts_from(PACK)
    kinds = {f["kind"] for f in lines}
    assert kinds == {"hours", "catalogue", "item", "faq"}   # the price list and the notes are not here (the notes come the usual way)
    text = " ".join(f["text"] for f in lines)
    assert "Sunrise Heights 3 BHK (Apartment): Available" in text and "Bridal Red Kanchi" in text
    assert "Rs" not in text and "125" not in text and "85,00,000" not in text and "150" not in text   # an amount in a description or an FAQ answer is removed, the price list is not read
    assert list_facts.facts_from(None) == [] and list_facts.facts_from("x") == [] and list_facts.facts_from({}) == []


class Repo:
    def __init__(self, pack: Any = None, fail: bool = False) -> None:
        self.pack, self.fail, self.reads = pack, fail, 0
        self.seen: list[list[dict[str, Any]]] = []

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return [{"enquiry_id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()), "lead_id": str(uuid.uuid4()), "text": "Do you have 3 BHK flats?", "facts": [{"kind": "faq", "text": "approved"}], "business": "Agency"}]

    def notes(self, token: str, tenant_id: uuid.UUID) -> str:
        return ""

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.reads += 1
        if self.fail:
            raise RepositoryError("down")
        return self.pack or {}

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
        return {"outcome": "submitted", "message": {"status": "queued"}}

    def skip(self, *a: Any) -> dict[str, Any]:
        return {"outcome": "skipped"}

    def note(self, *a: Any) -> dict[str, Any]:
        return {}


class Drafter:
    def __init__(self, repo: Repo) -> None:
        self.repo = repo

    def draft(self, item: dict[str, Any]) -> Draft:
        self.repo.seen.append(item.get("facts") or [])
        return Draft(text="Yes, a 3 BHK is available.", language="en", gloss_en="", confidence=0.9, wants_person=False)


def test_with_the_setting_on_the_lists_reach_the_model_and_with_it_off_they_do_not() -> None:
    on = Repo(PACK)
    AutoReplyRunner(on, Drafter(on), lists_on=True).run("tok")
    assert on.reads == 1 and any(f["kind"] == "item" and "Sunrise Heights" in f["text"] for f in on.seen[0]) and any(f["text"] == "approved" for f in on.seen[0])
    off = Repo(PACK)
    AutoReplyRunner(off, Drafter(off)).run("tok")
    assert off.reads == 0 and [f["text"] for f in off.seen[0]] == ["approved"]


def test_a_failing_read_leaves_the_reply_with_what_it_had() -> None:
    repo = Repo(PACK, fail=True)
    result = AutoReplyRunner(repo, Drafter(repo), lists_on=True).run("tok")
    assert result.answered == 1 and [f["text"] for f in repo.seen[0]] == ["approved"]
