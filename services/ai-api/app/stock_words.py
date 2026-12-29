# ruff: noqa: E501
"""A count of pieces the owner typed into a name ("Semi silk sarees - about 100 pieces"): the assistant never says how many pieces the shop has (owner's rule, 29 Dec 2026). Pure, no I/O.

`cut(name, is_range)`: the name without such a tail, or None when a tail is there but cannot be cut cleanly (the caller then leaves the whole name out). The tail is cut only when EVERY word of it is a count
word (a number, a number word, a range of numbers, "about", "plus", "more than", "pieces", "in stock" ... in en, te, hi and kn); one other word in it and nothing is cut. An exact price keeps its full
name ("Bangles 12 pcs: Rs 120", "Momos 6 pcs") unless the tail says it is a stock ("about", "+", "more than", "in stock", "left", "available")."""

from __future__ import annotations

import re
import unicodedata

_NUM_WORDS = frozenset("""
ten twenty thirty forty fifty sixty seventy eighty ninety hundred hundreds thousand
పది ఇరవై ముప్పై నలభై యాభై అరవై వంద వందల వెయ్యి వేల
दस बीस तीस चालीस पचास साठ सत्तर अस्सी नब्बे सौ हजार हज़ार
ಹತ್ತು ಇಪ್ಪತ್ತು ಮೂವತ್ತು ನಲವತ್ತು ಐವತ್ತು ಅರವತ್ತು ನೂರು ಸಾವಿರ""".split())
# words that say "this many are there" (a stock), not what the thing is
_STOCKY = frozenset("""
about approx approx. approximately around nearly over above plus more than upto up+to min minimum qty quantity total only just stock stocks available availability left remaining ready in
సుమారు దాదాపు కంటే ఎక్కువ పైగా పైన స్టాక్ ఉన్నాయి ఉంది మిగిలాయి మిగిలి
लगभग करीब क़रीब से ज्यादा ज़्यादा अधिक ऊपर स्टॉक उपलब्ध बचे बची हैं है
ಸುಮಾರು ಕ್ಕಿಂತ ಹೆಚ್ಚು ಮೇಲೆ ಸ್ಟಾಕ್ ಇದೆ ಇವೆ ಉಳಿದಿವೆ""".split())
# the things counted
_THINGS = frozenset("""
piece pieces pc pcs nos no. numbers units unit items item sarees saree saris sari blouses dresses suits sets
పీస్ పీసులు పీసెస్ పీస్‌లు ముక్కలు చీరలు
पीस पीसेस पीसेज पीसेज़ नग साड़ियाँ साड़ियां
ಪೀಸ್ ಪೀಸುಗಳು ಪೀಸ್‌ಗಳು ಪೀಸಸ್ ಸೀರೆಗಳು""".split())
_JOIN = frozenset({"to", "-", "–", "or", "se", "से", "నుంచి", "ರಿಂದ", "and"})
# a word for pieces or stock that may not stay in a name once its count is gone
_LEFTOVER = frozenset({w for w in _THINGS if w not in {"items", "item", "sarees", "saree", "saris", "sari", "blouses", "dresses", "suits", "sets", "చీరలు", "साड़ियाँ", "साड़ियां", "ಸೀರೆಗಳು"}}
                      | {"stock", "स्टॉक", "స్టాక్", "ಸ್ಟಾಕ್", "qty", "quantity"})
_STOCK_SIGNS = frozenset({"about", "approx", "approx.", "approximately", "around", "nearly", "over", "above", "plus", "more", "upto", "+", "stock", "available", "left", "remaining",
                          "సుమారు", "దాదాపు", "ఎక్కువ", "పైగా", "స్టాక్", "మిగిలాయి", "लगभग", "करीब", "क़रीब", "ज्यादा", "ज़्यादा", "अधिक", "स्टॉक", "उपलब्ध", "बचे", "ಸುಮಾರು", "ಹೆಚ್ಚು", "ಸ್ಟಾಕ್", "ಉಳಿದಿವೆ"})
_SEP = "-–—,:;(|/"
_TOKEN = re.compile(r"\d[\d,]*\+?|[^\s\d" + re.escape(_SEP) + r")+]+|\+|[" + re.escape(_SEP) + r")]")


def _word(token: str) -> str:
    return unicodedata.normalize("NFC", token).lower().replace("\u200c", "").replace("\u200d", "").strip(".")


def _kind(piece: str) -> str:
    """n: a number; c: a count word; s: a separator; o: anything else."""
    w = _word(piece)
    if piece[0].isdigit() or w in _NUM_WORDS:
        return "n"
    if piece in _SEP or piece == ")":
        return "s"
    if w in _STOCKY or w in _THINGS or w in _JOIN or w == "+" or piece.replace("\u200c", "") in _THINGS:
        return "c"
    return "o"


def cut(name: str, is_range: bool = True) -> str | None:
    """The name without a count tail; the name as it is when it has none; None when it has one that cannot be cut cleanly."""
    text = " ".join(unicodedata.normalize("NFC", name).split())
    spans = [(m.start(), m.group(0)) for m in _TOKEN.finditer(text)]
    start = len(spans)
    while start > 0 and _kind(spans[start - 1][1]) in ("n", "c", "s"):   # the run of count words and separators at the end
        start -= 1
    while start < len(spans) and _kind(spans[start][1]) == "c" and _word(spans[start][1]) not in _STOCKY and spans[start][1] != "+":   # the thing itself stays: "Silk sarees 100 pieces"
        start += 1
    run = [t for _, t in spans[start:]]
    words = {_word(t) for t in run}
    has_number = any(_kind(t) == "n" for t in run)
    says_count = bool(words & (_LEFTOVER | _STOCKY)) or any(t.endswith("+") for t in run) or any(t.replace("\u200c", "") in _LEFTOVER for t in run)   # ("Rs 499 Saree": no count word, nothing is cut)
    if not (has_number and says_count) or start == 0:
        kept = text   # no count tail (a name that is all count words is left as it is)
    elif not is_range and not (words & _STOCK_SIGNS or any(t.endswith("+") for t in run) or {"in", "stock"} <= words):
        return text   # an exact price: "Bangles 12 pcs" is what is sold
    else:
        kept = text[: spans[start][0]].rstrip(" " + _SEP)
    if not kept or _left(kept):
        return None
    return kept


def _left(name: str) -> bool:
    """A count word or a number beside one is still in the name: the tail was not cut cleanly."""
    tokens = [m.group(0) for m in _TOKEN.finditer(name)]
    for i, t in enumerate(tokens):
        w = _word(t)
        if w in _LEFTOVER or t.replace("\u200c", "") in _LEFTOVER:
            return True
        if (w == "more" and i + 1 < len(tokens) and _word(tokens[i + 1]) == "than") or w in {"approx", "approximately", "సుమారు", "लगभग", "ಸುಮಾರು"}:
            return True
    return False
