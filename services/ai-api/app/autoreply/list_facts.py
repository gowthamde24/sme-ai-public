# ruff: noqa: E501
"""What the automatic WhatsApp reply may say about the business's catalogue and lists (9 Dec 2026, off unless AUTO_REPLY_LISTS): the same facts a phone call reads, taken from the same function, so a customer who asks "do you have 3 BHK flats?" or "which classes do you run?"
gets an answer from the owner's own list and not "I will ask the owner". Only what names a thing and says whether it is there: the hours, the catalogue and list items (a name, a category word, an availability word and a short description) and the FAQ answers.
NO price travels with it: the reply's prompt says never to state a price, and a reply that is about money is held for the Owner, as before. Pure: no I/O."""

from __future__ import annotations

from typing import Any

from app.telephony import fact_pack

KINDS = frozenset({"hours", "category", "catalogue", "item", "sold", "faq"})
MAX_LINES = 40


def facts_from(raw: Any) -> list[dict[str, str]]:
    """The fact lines of the pack that name things (no price), at most 40, each as the reply's fact shape {kind, text}."""
    if not isinstance(raw, dict):
        return []
    pack = fact_pack.build({**raw, "notes": "", "list_names": None})   # the reply reads no notes and no bare names from here: they must not take room from the facts it does read
    return [{"kind": f["kind"], "text": f["text"]} for f in pack.facts if f["kind"] in KINDS][:MAX_LINES]
