"""Matching a spoken or typed name to the workspace's contacts, whatever the script (owner, 14 Nov 2026: "Yashwanth Reddy ki call cheyyi" said in Telugu is "యశ్వంత్ రెడ్డి").

A name is reduced to its CONSONANT SKELETON, the sounds that carry it: the vowels, the soft "h" and "y" and the doubled letters fall away, and Telugu, Hindi and Kannada letters are mapped to the same few
sounds as the Latin ones ( శ ష స and "sh" and "s" are one sound, ట త and "t" and "th" too, వ and "w" and "v"). "Yashwanth" and "యశ్వంత్" both become "svnt"; "Reddy" and "రెడ్డి" both become "rd".
Two names match when every word of the asked name matches a word of the contact's name (exactly, or very nearly: a spelling slip in a longer word). One word is enough ("Yashwanth" finds "Yashwanth Reddy").
Pure code, no model, no database: the same words always give the same answer."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_LATIN_DIGRAPHS = (("sh", "s"), ("ch", "C"), ("th", "t"), ("dh", "d"), ("kh", "k"), ("gh", "g"), ("bh", "b"), ("ph", "p"), ("jh", "j"), ("ck", "k"), ("ee", "i"), ("oo", "u"))
_LATIN_SOUND = {"w": "v", "z": "s", "q": "k", "f": "p", "c": "k"}
_LATIN_DROP = set("aeiouyh")   # vowels and the soft sounds carry no weight

# the 33 consonants of each script in their fixed order (velar, palatal, retroflex, dental, labial, then y r l v sh ss s h) and the sound each one is; aspirates fold into their plain letter, dental and retroflex into one
_ORDER = ("k", "k", "g", "g", "n", "C", "C", "j", "j", "n", "t", "t", "d", "d", "n", "t", "t", "d", "d", "n", "p", "p", "b", "b", "m", "", "r", "l", "v", "s", "s", "s", "")
_SCRIPTS = ("కఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరలవశషసహ", "ಕಖಗಘಙಚಛಜಝಞಟಠಡಢಣತಥದಧನಪಫಬಭಮಯರಲವಶಷಸಹ", "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह")
_INDIC: dict[str, str] = {}
for _script in _SCRIPTS:
    for _ch, _sound in zip(_script, _ORDER, strict=True):
        _INDIC[_ch] = _sound
_INDIC.update({"ళ": "l", "ಳ": "l", "ळ": "l", "ఱ": "r", "ಱ": "r"})
_INDIC.update({"ృ": "r", "ೃ": "r", "ृ": "r"})   # the vowel in "కృష్ణ" is written "ri" in Latin letters: it carries the "r"
_INDIC_NASAL = {"ం", "ಂ", "ं", "ँ"}


def _skeleton_latin(word: str) -> str:
    w = word.lower()
    for a, b in _LATIN_DIGRAPHS:
        w = w.replace(a, b)
    out: list[str] = []
    for ch in w:
        ch = _LATIN_SOUND.get(ch, ch)
        if ch in _LATIN_DROP or not ch.isalpha():
            continue
        out.append(ch)
    return _collapse("".join(out))


def _collapse(text: str) -> str:
    return re.sub(r"(.)\1+", r"\1", text)


def _skeleton_indic(word: str) -> str:
    out: list[str] = []
    for ch in word:
        if ch in _INDIC_NASAL:
            out.append("n")
        elif ch in _INDIC:
            out.append(_INDIC[ch])
    return _collapse("".join(out))


def _has_indic(word: str) -> bool:
    return any(0x0900 <= ord(ch) <= 0x0DFF for ch in word)


def words_of(name: str) -> list[str]:
    cleaned = unicodedata.normalize("NFC", name or "")
    return [p for p in re.split(r"[\s.,'’\-_/]+", cleaned) if p]


def skeleton(word: str) -> str:
    """The consonant skeleton of ONE word, in any of the scripts above. A number is its digits ("3" and "4" are different words: "Pure silk 3-cord" is not "Pure silk 4-cord")."""
    if word.isdigit():
        return word
    if _has_indic(word):
        # a mixed word ("Reddyకి": the Latin name with a Telugu ending) keeps its Latin part only
        latin = "".join(ch for ch in word if ch.isascii() and ch.isalpha())
        return _skeleton_latin(latin) if len(latin) >= 2 else _skeleton_indic(word)
    return _skeleton_latin(word)


# a trailing "ki/ku/gaaru/garu" glued to a name in Latin Telugu ("Ravi ki call cheyyi") is not part of it; and the polite words are not names
_NOISE = {"ki", "ku", "ni", "garu", "gaaru", "gari", "mr", "mrs", "ms", "shri", "sri", "smt", "అన్న", "గారు", "గారికి", "ji", "jee", "जी", "జీ", "జి", "ಜೀ", "ಜಿ"}
_SUFFIXES = ("కి", "కు", "ని", "గారికి", "గారు", "ಗೆ", "ಅವರಿಗೆ", "को")


def _strip_suffix(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) > len(suffix) + 1:
            return word[: -len(suffix)]
    return word


def keys_of(name: str) -> list[str]:
    keys = []
    for word in words_of(name):
        word = _strip_suffix(word)
        if word.lower() in _NOISE:
            continue
        key = skeleton(word)
        if key:
            keys.append(key)
    return keys


def without_courtesy(name: str) -> str:
    """The name without "garu", "ji", "Mr" and the like, for a database search: "Ravi ji" searched as written finds "Ravi Jindal" and misses "Ravi"."""
    return " ".join(w for w in (name or "").split() if w.strip(".").lower() not in _NOISE) or (name or "")


def _near(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def matches(asked: str, name: str) -> bool:
    """Is `name` (a contact) the person `asked` for? Every word asked for must be one of the contact's words."""
    wanted = keys_of(asked)
    have = keys_of(name)
    if not wanted or not have:
        return False
    return all(any(_near(w, h) for h in have) for w in wanted)


def score(asked: str, name: str) -> float:
    """How close (0 to 1): 1 for the same words, lower when the contact has more words than were asked."""
    wanted, have = keys_of(asked), keys_of(name)
    if not wanted or not have or not matches(asked, name):
        return 0.0
    return len(wanted) / max(len(have), len(wanted))


_PUNCTUATION = re.compile(r"[:;!?…।॥\"“”«»()\[\]{}<>|=+*#&~`^\\]+")


def _written_words(name: str) -> list[str]:
    """The name's words as they are written: case, the Hindi dot, joiners and brackets aside; a Latin name with a Telugu ending keeps its Latin part."""
    out = []
    for word in words_of(_PUNCTUATION.sub(" ", name or "")):   # "send Kalyani: hi" names Kalyani
        word = _strip_suffix(word)
        latin = "".join(ch for ch in word if ch.isascii() and ch.isalpha())
        if _has_indic(word) and len(latin) >= 2:
            word = latin
        word = unicodedata.normalize("NFD", word).replace("\u093c", "").replace("\u200c", "").replace("\u200d", "")
        word = unicodedata.normalize("NFC", word).casefold()
        if word and word not in _NOISE:
            out.append(word)
    return out


def _block(word: str) -> int:
    """0 for Latin, else the 128-letter block of the Indian script."""
    return next((ord(ch) >> 7 for ch in word if 0x0900 <= ord(ch) <= 0x0DFF), 0)


# the first vowel of a word, in five classes. The three scripts above share one layout of vowels inside their blocks (independent letters and vowel signs).
_INDIC_VOWEL = {0x05: "a", 0x06: "a", 0x07: "i", 0x08: "i", 0x09: "u", 0x0A: "u", 0x0B: "i", 0x0D: "e", 0x0E: "e", 0x0F: "e", 0x10: "a", 0x11: "o", 0x12: "o", 0x13: "o", 0x14: "o"}
_INDIC_SIGN = {0x3E: "a", 0x3F: "i", 0x40: "i", 0x41: "u", 0x42: "u", 0x43: "i", 0x45: "e", 0x46: "e", 0x47: "e", 0x48: "a", 0x49: "o", 0x4A: "o", 0x4B: "o", 0x4C: "o"}
_LATIN_FIRST = (("ee", "i"), ("oo", "u"), ("ai", "a"), ("au", "o"), ("ou", "o"))
_VIRAMA, _NUKTA = 0x4D, 0x3C


def first_sound(word: str) -> tuple[bool, str]:
    """(does the word start with a vowel, its first vowel as a, i, u, e or o; "" when it shows none). "కిరణ్" and "Kiran" are (False, "i"); "Karan" is (False, "a")."""
    if _block(word):
        letters = [ord(ch) & 0x7F for ch in word if 0x0900 <= ord(ch) <= 0x0DFF]
        if not letters:
            return False, ""
        if letters[0] in _INDIC_VOWEL:
            return True, _INDIC_VOWEL[letters[0]]
        joined = False   # the consonant before was joined to this one (a cluster): the vowel comes after the cluster
        for n, code in enumerate(letters[1:], start=1):
            if code in _INDIC_SIGN:
                return False, _INDIC_SIGN[code]
            if code == _VIRAMA:
                joined = True
            elif code != _NUKTA:
                if not joined:
                    return False, "a"   # a consonant with no sign carries its own "a"
                joined = False
                if n == len(letters) - 1:
                    return False, "a"
        return False, "a"
    text = "".join(ch for ch in word.casefold() if ch.isascii() and ch.isalpha())
    for i, ch in enumerate(text):
        if ch in "aeiou":
            pair = next((sound for letters_, sound in _LATIN_FIRST if text.startswith(letters_, i)), ch)
            return i == 0, pair
    return False, ""


def _same_start(a: str, b: str) -> bool:
    """Across scripts the consonants alone are too little ("Kiran", "Karan"): both words start the same way too. A word that shows no vowel ("Md") does not decide."""
    one, two = first_sound(a), first_sound(b)
    return not one[1] or not two[1] or one == two


def written_alike(asked: str, name: str) -> bool:
    """Is every word asked for written the same in the contact's name? Sound alone is trusted only ACROSS scripts: "Kiran" and "Karan", "Anil" and "Neela" sound alike here and are different people."""
    wanted, have = _written_words(asked), _written_words(name)
    return bool(wanted) and all(any(w == h if _block(w) == _block(h) else _near(skeleton(w), skeleton(h)) and _same_start(w, h) for h in have) for w in wanted)


_LATIN_ENDINGS = ("ki", "ku", "ni", "ko", "ge", "s")


def _holds(heard: str, word: str) -> bool:
    """Is the word of a name this word of the owner's message? The same written word, with an ending allowed; across scripts, the same sound."""
    if _block(heard) != _block(word):
        return bool(skeleton(word)) and _near(skeleton(heard), skeleton(word)) and _same_start(heard, word)
    if _block(word):
        return heard.startswith(word)
    return heard == word or any(heard == word + ending for ending in _LATIN_ENDINGS)


def words_given(asked: str, said: str) -> list[str]:
    """The words of `asked` that the owner's own message holds. A model can fill a name from earlier chat (8 Dec 2026: "call test" became "Test Two"): only what is in this message counts as the owner naming."""
    heard = _written_words(said)
    return [word for word in words_of(asked) if (keys := _written_words(word)) and any(_holds(h, keys[0]) for h in heard)]


def all_given(asked: str, said: str) -> bool:
    wanted = [word for word in words_of(asked) if _written_words(word)]
    return bool(wanted) and len(words_given(asked, said)) == len(wanted)


def the_one(asked: str, contacts: list[str]) -> int | None:
    """Which of these contacts is clearly the one asked for (its index), or None: ASK. Exactly one carries the full name, or else only one matches at all; and in either case it is written as it was asked for.
    Never "the shortest of several" (8 Dec 2026: "call test" matched fifteen people and rang the one with the fewest words). A contact the database found only because the letters occur inside its name
    ("Ravi" in "Aravind") does not match."""
    scores = [score(asked, name) for name in contacts]
    full = [i for i, s in enumerate(scores) if s == 1.0 and written_alike(asked, contacts[i])]
    if len(full) == 1:
        return full[0]
    hits = [i for i, s in enumerate(scores) if s > 0]
    return hits[0] if not full and len(hits) == 1 and written_alike(asked, contacts[hits[0]]) else None
