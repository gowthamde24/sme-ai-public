"""Words of categories, all code, no model: when two words are the same one, and which words are PROPOSED for the items without a category. Nothing here saves: the person ticks a proposal and the web sends it to /assign."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.catalogue.vocab import FABRIC_LABEL

MAX_NAME = 60
MAX_WORDS = 60
MAX_ITEMS = 100
_NOT_A_KIND = frozenset({"other", "others", "general", "misc", "miscellaneous", "all"})   # "Other" is the absence of a category, never one


def key(word: str) -> str:
    """The same rule as the database's app.category_key: case, spaces and the invisible joiners do not matter."""
    plain = unicodedata.normalize("NFC", word or "").replace("\u200c", "").replace("\u200d", "")
    return re.sub(r"\s+", "", plain).lower()


def spelling(word: str, *known: list[str]) -> str | None:
    """The word as one of the known lists writes it (the first list wins), or None."""
    wanted = key(word)
    return next((w for words in known for w in words if key(w) == wanted), None)


def _parts(name: str) -> list[str]:
    return [p for p in (key(part) for part in re.split(r"[^\w\u0900-\u0dff\u200c\u200d]+", name)) if p]


def _holds(parts: list[str], wanted: str) -> bool:
    """Is the word in the name as whole words, written together or apart ("Kanchi pattu", "Kanchipattu")? "Silk" is not in "Silkworm"."""
    for start in range(len(parts)):
        joined = ""
        for part in parts[start:]:
            joined += part
            if joined == wanted:
                return True
            if len(joined) >= len(wanted):
                break
    return False


def proposals(material: dict[str, Any]) -> dict[str, Any]:
    """{words, possible_same} of the contract from what the database hands over (public.sell_category_material). An item is proposed for ONE word: the longest one its name holds; a fabric only when no word fits."""
    words: dict[str, dict[str, Any]] = {}

    def add(name: Any, source: str, category_id: Any = None) -> None:
        text = " ".join(str(name or "").split())
        if text and len(text) <= MAX_NAME and key(text) and key(text) not in words and (source == "yours" or key(text) not in _NOT_A_KIND):
            words[key(text)] = {"name": text, "category_id": category_id, "from": source, "products": []}

    for own in material.get("yours") or []:
        add(own.get("name"), "yours", own.get("id"))
    for word in material.get("lists") or []:
        add(word, "lists")
    for word in material.get("starters") or []:
        add(word, "starter")
    by_length = sorted(words, key=lambda k: -len(k))   # (stable: the shop's own words first among equals)
    for item in material.get("items") or []:
        parts = _parts(str(item.get("name") or ""))
        found = next((k for k in by_length if _holds(parts, k)), None)
        if found is None:
            label = FABRIC_LABEL.get(str(item.get("fabric") or ""), "")
            add(label, "fabric")
            found = key(label) if key(label) in words else None
        if found is not None and len(words[found]["products"]) < MAX_ITEMS:
            words[found]["products"].append({"kind": item["kind"], "id": item["id"], "name": item["name"]})
    # what fits something comes first; a word of the shop with nothing to put in it is no proposal; a word it does not have yet still is one
    shown = [w for w in words.values() if w["products"] or w["from"] != "yours"]
    shown.sort(key=lambda w: not w["products"])
    return {"words": shown[:MAX_WORDS], "possible_same": material.get("possible_same") or []}
