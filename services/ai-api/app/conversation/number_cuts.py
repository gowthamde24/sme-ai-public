"""Where a streamed reply may be cut so that a number is never torn apart (24 Dec 2026). The voice gets a reply in pieces, and the money check sees one piece at a time: "₹15," + "000." made it read Rs 15 and block a listed price,
"Rs." + "14,000" let a wrong price out, and so did "fourteen" + "thousand rupees". A number, its scale words, its currency word and a clock time stay in one piece. Pure."""

# ruff: noqa: E501
from __future__ import annotations

import re

from app.telephony import clock_words
from app.telephony.clock_words import nfc

_L = r"[\w\u0900-\u0DFF]"
_CURRENCY = r"(?:₹|rs|inr|rupees?|రూ|రూపాయ\S*|రూపీ\S*|రుపీ\S*|रु|रुप\S*|रूप\S*|ರೂ|ರೂಪಾಯ\S*|ರೂಪೀ\S*|ರುಪೀ\S*)"
_ABBREVIATION = re.compile(rf"(?:^|(?<!{_L}))(?:rs|inr|రూ|रु|रू|ರೂ)$", re.IGNORECASE)
_SCALES = ("ఒక", "ఒక్క", "నూరు", "నూట", "hundred", "thousand", "lakh", "lakhs", "lac", "crore", "crores", "half", "వంద", "వందల", "వందలు", "వెయ్యి", "వేల", "వేలు", "లక్ష", "లక్షల", "లక్షలు", "కోటి", "కోట్లు", "కోట్ల", "नब्बे", "सौ", "हज़ार", "हजार", "लाख", "करोड़", "डेढ़", "ढाई", "साढ़े", "सवा", "पौने",
           "ನೂರು", "ನೂರ", "ಸಾವಿರ", "ಸಾವಿರದ", "ಲಕ್ಷ", "ಲಕ್ಷದ", "ಕೋಟಿ", "ಅರ್ಧ", "sixty", "seventy", "eighty", "ninety", "అరవై", "డెబ్బై", "ఎనభై", "తొంభై", "ಅರವತ್ತು", "ಎಪ್ಪತ್ತು", "ಎಂಬತ್ತು", "ತೊಂಬತ್ತು",
           "zero", "సున్నా", "సున్న", "జీరో", "शून्य", "ज़ीरो", "जीरो", "ಸೊನ್ನೆ", "ಶೂನ್ಯ", "ಝೀರೋ", "ಜೀರೋ", "ಝೀರೊ", "ಜೀರೊ", "అర", "डेढ", "साढे", "अट्ठारह", "ಒಂದೂವರೆ", *(ten + one for ten in ("ಅರವತ್ತ", "ಎಪ್ಪತ್ತ", "ಎಂಬತ್ತ", "ತೊಂಬತ್ತ") for one in clock_words._KN_JOIN.values()))
_HI_MORE = "साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे पांच पन्द्रह".split()
_WORDS = frozenset(nfc(w).casefold() for w in [*_SCALES, *_HI_MORE, *(part for language in clock_words.LANGUAGES for n in range(1, 60) for part in clock_words.number(n, language).split()), *(h for table in (clock_words._TE_HALVES, clock_words._KN_PARTS, clock_words._TE_H, clock_words._KN_H) for h in table)])
_FIGURES = re.compile(rf"(?:{_CURRENCY}\.?)?\d[\d,.:/-]*k?\+?|{_CURRENCY}\.?", re.IGNORECASE)
_STEMS = re.compile(r"(?:వేల|వంద|వెయ్యి|రెండొంద|మూడొంద|నాలుగొంద|ఐదొంద|ఆరొంద|ఏడొంద|ఎనిమిదొంద|తొమ్మిదొంద|లక్ష|కోట్ల|हज|लाख|ಸಾವಿರ|ನೂರ|ಲಕ್ಷ|thousand|hundred|lakh)\S*|\S*ನೂರ(?:ು|ಾ)?\S?", re.IGNORECASE)   # (ಐನೂರು, ಇನ್ನೂರು)
_HALVES = re.compile(r"\S+(?:న్నర|ೂವರೆ)(?:(?:కి|కు|ಕ್ಕೆ|ಗೆ)|(?:వేల|వంద|లక్ష|ಸಾವಿರ|ನೂರ|ಲಕ್ಷ)\S*)?")   # పదిహేడున్నర, ಹದಿನೆಂಟೂವರೆ: seventeen and a half (thousand)
_JOINED = re.compile(r"(\S+?)(?:వేల|వంద|ಸಾವಿರ|हज)\S*")   # "పదిహేనువేలు"


LIST_MAX = 70   # a list of prices that is still going on after so many characters is cut at one of its commas: nobody waits for its end


def is_numberish(word: str) -> bool:
    """A figure, a number word, a scale word or a word of currency."""
    bare = nfc(word).strip("()\"'“”‘’,.!?।").casefold()
    if bool(bare) and (bare in _WORDS or bool(_FIGURES.fullmatch(bare)) or bool(_STEMS.fullmatch(bare)) or bool(_HALVES.fullmatch(bare))) or ((m := _JOINED.fullmatch(bare)) is not None and m[1] in _WORDS):
        return True
    parts = re.split(r"[-\u2010-\u2013]", bare)   # "twenty-one", "seventy-five"
    return len(parts) > 1 and all(p in _WORDS or p in ("and", "a") or bool(_STEMS.fullmatch(p)) for p in parts) and parts[0] in _WORDS


def between_numbers(buf: str, i: int) -> bool | None:
    """Is the comma at `i` a breath inside one amount ("twenty thousand, five hundred rupees")? A list ("300, 500 and 700 rupees") stays together as well. None: the word after it is not here yet."""
    before = buf[:i].split()
    if not before or not is_numberish(before[-1]):
        return False
    after = re.match(r"\s*(\S+)(?=\s|[,;!?।])", buf[i + 1:])
    return None if after is None else is_numberish(after[1])


def _comma_in_a_list(buf: str, start: int, end: int) -> int | None:
    """After the last comma between two figures of a long list of prices: each figure is whole there."""
    words = [m.end() for m in re.finditer(r"(\S+),\s+(?=([^,]+)[\s,])", buf[:end]) if m.start() >= start and _whole_before(m[1], m[2])]
    found = [m.end() for m in re.finditer(rf"\d,\s+(?=(?:{_CURRENCY}\.?\s*)?\d)", buf[:end], re.IGNORECASE) if m.start() >= start]
    return max([*found, *words], default=None)


_RANKS = tuple(re.compile(rx, re.IGNORECASE) for rx in ("hundred|వంద|సొంద|దొంద|డొంద|లుగొంద|రొంద|सौ|ನೂರ", "thousand|వేల|వెయ్యి|हज|ಸಾವಿರ", "lakh|lac|లక్ష|लाख|ಲಕ್ಷ", "crore|కోట|करोड|ಕೋಟಿ"))


def _whole_before(word: str, following: str) -> bool:
    """Is the amount before a comma complete? "ten thousand, twelve thousand": the next one has as large a scale. "twenty thousand, five hundred": it goes on."""
    if re.fullmatch(_CURRENCY, word, re.IGNORECASE):
        return is_numberish(following.split()[0])
    rank = max((i for i, rx in enumerate(_RANKS) if rx.search(word)), default=-1)
    after = [w for w in following.split() if is_numberish(w)]
    return rank >= 0 and max((i for w in after for i, rx in enumerate(_RANKS) if rx.search(w)), default=-1) >= rank


def after_currency(before: str) -> bool:
    """Does a full stop here belong to "Rs." with its amount still to come? ("500 Rs." at the end of a sentence is an end.)"""
    found = _ABBREVIATION.search(before)
    if found is None:
        return False
    words = before[: found.start()].split()
    return not (words and is_numberish(words[-1]))


_TITLE = re.compile(rf"(?:^|(?<!{_L}))(?:dr|mr|mrs|ms|smt|prof|డా|डॉ|ಡಾ)$", re.IGNORECASE)
_NUMBER_SIGN = re.compile(rf"(?:^|(?<!{_L}))no$", re.IGNORECASE)


def ends_no_sentence(before: str, after: str) -> bool | None:
    """The full stop of "Dr. Rao" and "No. 5" (review, 24 Dec 2026). None: "No." may still be followed by its number."""
    if _TITLE.search(before):
        return True
    if _NUMBER_SIGN.search(before) is None:
        return False
    return after.lstrip()[:1].isdigit() if after.strip() else None


def in_am_pm(before: str, after: str) -> bool:
    """The full stops of "10:30 a.m. to": not an end, unless a new sentence begins after it."""
    if re.search(r"\d\s*[ap]$", before, re.IGNORECASE):
        return not after or after[0] in "mM"
    return bool(re.search(r"\d\s*[ap]\.m$", before, re.IGNORECASE)) and not re.match(r"\s+[A-Z\u0900-\u0DFF]", after)


def in_figures(buf: str, i: int) -> bool | None:
    """Is the comma or colon at `i` inside a number ("15,000", "10:30")? None: the text after it is not here yet."""
    if not i or not buf[i - 1].isdigit():
        return False
    return None if i + 1 == len(buf) else buf[i + 1].isdigit()


def safe_cut(buf: str, cut: int, *, longest: int, shortest: int = 12) -> int | None:
    """Where to cut a reply that has no mark yet and is long enough: at `cut` (just after a space), or before the number or the time that a cut there would tear. When that number begins the piece, after it; None: its end is not here yet
    and the piece is still shorter than `longest`."""
    if (span := clock_words.day_long_at(buf, cut)) is not None:   # "ఉదయం పదిన్నర నుంచి రాత్రి | ఎనిమిదిన్నర వరకు": the hours of a day are one thing, with the word that follows them
        start, end = span
        if start >= shortest:
            return start
        if end is not None:
            return end
        return None if len(buf) < longest else cut
    cut = clock_words.cut_before_a_time(buf, cut, shortest=shortest)   # ("ten | five hundred": what looked like the beginning of a time may be the end of a number, so the words before it are looked at too)
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", buf)]
    left = [w for w in words if w[1] <= cut]

    def part(i: int) -> bool:   # "two hundred and fifty": the "and" between is part of it
        word = buf[slice(*left[i])]
        if word.casefold() == "a" and i > 1 and buf[slice(*left[i - 1])].casefold() == "and":   # "eighteen and a half thousand"
            return is_numberish(buf[slice(*left[i - 2])])
        return is_numberish(word) or (i > 0 and nfc(word).casefold() in ("and", "మరియు", "और", "ಮತ್ತು") and is_numberish(buf[slice(*left[i - 1])]))

    if not left or not part(len(left) - 1) or buf[left[-1][1] - 1] == ";" or (buf[left[-1][1] - 1] == "," and between_numbers(buf, left[-1][1] - 1) is False):
        return cut
    k = len(left) - 1
    while k and part(k - 1):
        k -= 1
    if left[k][0] >= shortest:
        return left[k][0]
    at = _comma_in_a_list(buf, left[k][0], min(len(buf), longest)) if len(buf) >= LIST_MAX else None
    for start, _ in words[len(left):-1]:   # (the last word may still be growing)
        if not is_numberish(buf[start:].split(None, 1)[0]):
            return at if at is not None and start > longest else start
    if at is not None:
        return at
    return None if len(buf) < longest else cut
