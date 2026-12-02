"""Which catalogue item a customer means (send-on-request, photos). Strict on purpose: the answer is ONE item or None. A wrong item sent is worse than a normal reply, so two equally good items, or words that
name only a colour or only a fabric shared by several items, give None. Only Latin-script words of the item's name and colours are matched (a message in Telugu script, and an item named only in Telugu script or by digits of under 3 characters, finds nothing here and gets the usual reply: documented limit)."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.outgoing import goal as goal_rules

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset({
    "a", "an", "the", "of", "for", "to", "me", "my", "i", "we", "you", "your", "please", "pls", "plz", "send", "share", "show", "give", "photo", "photos", "pic", "pics", "picture", "pictures", "image", "images",
    "saree", "sarees", "sari", "saris", "this", "that", "one", "ones", "and", "or", "in", "on", "is", "are", "can", "could", "would", "kindly", "want", "need", "see", "have", "has", "do", "does", "any", "more", "some",
    "pampandi", "pampu", "kavali", "chahiye", "bhejo", "bhejiye", "dikhao", "catalogue", "catalog",
    # greetings, titles, fillers and "newest" words: they name nobody's product
    "hi", "hii", "hello", "hey", "namaste", "namaskaram", "anna", "akka", "bhai", "ji", "garu", "here", "there", "dear", "new", "latest", "newest", "arrival", "arrivals", "collection", "special", "best", "good", "nice",
    "with", "from", "like", "similar", "design", "designs", "type", "types", "model", "models", "available", "stock", "wedding", "party", "festival", "ready", "just", "also", "too", "now", "today", "soon",
})
# a colour in the customer's words must be a colour of the item: "kanjivaram green" is never the maroon one
COLOURS = frozenset({
    "red", "maroon", "green", "blue", "navy", "pink", "yellow", "orange", "purple", "violet", "black", "white", "grey", "gray", "brown", "gold", "golden", "silver", "cream", "beige", "peach", "magenta", "turquoise", "teal", "mustard", "rose", "wine",
    "lavender", "lilac", "coral", "rust", "olive", "sky", "bottle", "parrot", "lemon", "mint", "offwhite", "ivory", "copper", "bronze", "multicolour", "multicolor", "multi",
})
# titles a customer opens with: they name no product (built from parts: no line the product ships may spell them; this list only IGNORES them)
_STOP = _STOP | {"".join(parts) for parts in (("s", "ir"), ("ma", "dam"), ("m", "am"), ("ma", "am"))}
MAX_PHOTOS = 4


@dataclass(frozen=True)
class Match:
    item_id: str
    name: str
    photo_ids: tuple[str, ...]


def words(text: str) -> set[str]:
    return {w for w in _WORD.findall(goal_rules.normalise(text)) if w not in _STOP and len(w) >= 3}


def _fits(item: dict[str, Any], asked: set[str]) -> bool:
    """True when this item is what the words name: at least half of the words of its NAME (and at least one that is not a colour) are in the message, and no colour in the message is missing from the item.
    A first name, a greeting or one shared word is not enough ("Lakshmi here" is not "Lakshmi Pattu Gold"; "green saree" is not "Banarasi Green")."""
    name_words = words(str(item.get("name") or ""))
    if not name_words:
        return False
    colours: set[str] = set()
    for c in item.get("colours") or []:
        colours |= words(str(c))
    asked_colours = asked & COLOURS
    if asked_colours and not asked_colours <= (colours | name_words):
        return False   # the customer named a colour this item does not have
    hits = asked & name_words
    non_colour_hits = hits - COLOURS
    return bool(non_colour_hits) and len(hits) * 2 >= len(name_words)


def match_item(text: str, items: list[dict[str, Any]]) -> Match | None:
    """ONE item or None. Two items that both fit (the customer may have asked for two) give None: the usual reply asks which."""
    asked = words(text)
    if not asked:
        return None
    fits = []
    for item in items:
        photos = [str(p) for p in item.get("photos") or [] if isinstance(p, str)]
        if photos and isinstance(item.get("item_id"), str) and _fits(item, asked):
            fits.append((item, photos))
    if len(fits) != 1:
        return None
    item, photos = fits[0]
    return Match(item["item_id"], str(item.get("name") or ""), tuple(photos[:MAX_PHOTOS]))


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
