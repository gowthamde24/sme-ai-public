"""Which catalogue item a customer means (send-on-request, photos). Strict on purpose: the answer is ONE item or None. A wrong item sent is worse than a normal reply, so two equally good items, or words that
name only a colour or only a fabric shared by several items, give None. Only Latin-script words of the item's name, colour and fabric are matched (a message in Telugu script finds nothing here and gets the usual reply)."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset({
    "a", "an", "the", "of", "for", "to", "me", "my", "i", "we", "you", "your", "please", "pls", "plz", "send", "share", "show", "give", "photo", "photos", "pic", "pics", "picture", "pictures", "image", "images",
    "saree", "sarees", "sari", "saris", "this", "that", "one", "ones", "and", "or", "in", "on", "is", "are", "can", "could", "would", "kindly", "want", "need", "see", "have", "has", "do", "does", "any", "more", "some",
    "pampandi", "pampu", "kavali", "chahiye", "bhejo", "bhejiye", "dikhao", "catalogue", "catalog",
})
MAX_PHOTOS = 4


@dataclass(frozen=True)
class Match:
    item_id: str
    name: str
    photo_ids: tuple[str, ...]


def words(text: str) -> set[str]:
    return {w for w in _WORD.findall((text or "").lower()) if w not in _STOP and len(w) >= 3}


def _score(item: dict[str, Any], asked: set[str]) -> tuple[int, int]:
    """(hits in the item's NAME, hits in its colours and fabric). Only the name can decide alone."""
    name_words = words(str(item.get("name") or ""))
    other: set[str] = set()
    for c in item.get("colours") or []:
        other |= words(str(c))
    other |= words(str(item.get("fabric") or "").replace("_", " "))
    return len(asked & name_words), len(asked & other)


def match_item(text: str, items: list[dict[str, Any]]) -> Match | None:
    asked = words(text)
    if not asked:
        return None
    scored = []
    for item in items:
        photos = [str(p) for p in item.get("photos") or [] if isinstance(p, str)]
        if not photos or not isinstance(item.get("item_id"), str):
            continue
        n, o = _score(item, asked)
        if n or o:
            scored.append((n, o, item, photos))
    if not scored:
        return None
    scored.sort(key=lambda s: (-s[0], -s[1]))
    best = scored[0]
    if best[0] == 0:
        return None   # only a colour or a fabric matched: that names a kind, not one item
    if len(scored) > 1 and scored[1][:2] == best[:2]:
        return None   # two items are equally good: ask, do not guess
    item = best[2]
    return Match(item["item_id"], str(item.get("name") or ""), tuple(best[3][:MAX_PHOTOS]))


def catalogue_picks(items: list[dict[str, Any]]) -> Match | None:
    """The first photo of up to four different active items (the newest first), for "send me your catalogue". None when nothing has a photo."""
    picks: list[str] = []
    names: list[str] = []
    for item in items:
        photos = item.get("photos") or []
        if photos and isinstance(photos[0], str):
            picks.append(photos[0])
            names.append(str(item.get("name") or ""))
        if len(picks) == MAX_PHOTOS:
            break
    return Match("catalogue", ", ".join(n for n in names if n)[:300], tuple(picks)) if picks else None
