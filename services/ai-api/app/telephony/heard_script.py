"""A caller's words about the shop's hours that the recogniser wrote in the letters of ANOTHER language (24 Dec 2026): a Telugu line hears Hindi and Kannada and writes "శాం 6 బజే దుకాన్ ఖులీ రహతీ హే క్యా?", "సంజే 6 గంటెగే అంగడి ఇరుతా?".
The few words such a question is made of are put back into their own letters, so the readers of hours and times know them. Compared by sound (vowel length, breathed and doubled consonants do not count). Only when one word that belongs to
nothing but such a question (`_SURE`) is there; a word that means something in the letters it stands in (`keep`) stays. Only for understanding: the text itself is never shown or stored like this. Pure."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from functools import lru_cache

_BLOCKS = ((0x0900, 0), (0x0C00, 1), (0x0C80, 2))   # Hindi, Telugu, Kannada: the same letter stands at the same place of its block
_LETTERS = re.compile("[\u0900-\u0963\u0971-\u097f]+|[\u0c00-\u0c65]+[\u200c\u0c00-\u0c65]*|[\u0c80-\u0ce5]+[\u200c\u0c80-\u0ce5]*")
_SAME = str.maketrans({"ख": "क", "घ": "ग", "छ": "च", "झ": "ज", "ठ": "ट", "ढ": "ड", "थ": "त", "ध": "द", "फ": "प", "भ": "ब", "श": "स", "ष": "स", "ळ": "ल", "ऱ": "र", "ण": "न", "ँ": "ं", "़": None, "\u200c": None,
                       "ी": "ि", "ू": "ु", "े": "\u0946", "ै": "\u0946", "ो": "\u094a", "ौ": "\u094a", "ई": "इ", "ऊ": "उ", "ए": "\u090e", "ऐ": "\u090e", "ओ": "\u0912", "औ": "\u0912"})


def _block(word: str) -> int:
    return next((i for start, i in _BLOCKS if start <= ord(word[0]) < start + 0x80), -1)


@lru_cache(maxsize=4096)
def sound(word: str) -> str:
    start = next(s for s, i in _BLOCKS if i == _block(word))
    out = unicodedata.normalize("NFD", "".join(chr(ord(c) - start + 0x0900) if start <= ord(c) < start + 0x80 else c for c in unicodedata.normalize("NFC", word))).translate(_SAME)
    out = re.sub(r"(.)्\1", r"\1", out)                                    # ತ್ತ, త్త
    out = re.sub(r"[नमञङ]्(?=[क-ह])", "ं", out)                             # సన్జె, సంజె
    out = re.sub(r"(?<=[\u0946ि\u094a])ं$", "", out)                         # हैं, में
    return re.sub(r"ं$", "म", out).removesuffix("्")                        # శాం, शाम


# words of nothing but such a question; then the small ones, read only beside one of those
_SURE = (("दुकान बजे खुला खुली खुले खुलता खुलती खुलते खुलेगा खुलेगी खुलेंगे खोलते छुट्टी शाम सुबह तारीख इतवार इत्वार=इतवार दिवाली दीवाली रविवार सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार", "షాప్ షాపు దుకాణం గంటల గంటలకు గంటలకి తెరిచి తెరుస్తారు తెరుస్తారా మూస్తారు మూస్తారా మూసి సెలవు సెలవా సాయంత్రం ఉదయం ఆదివారం సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం",
          "ಅಂಗಡಿ ಗಂಟೆ ಗಂಟೆಗೆ ಗಂಟೆಗೇ ಗಂಟೆವರೆಗೆ ಗಂಟೆಯವರೆಗೆ ಗಂಟೆಯಿಂದ ಸಂಜೆ ಬೆಳಿಗ್ಗೆ ಬೆಳಗ್ಗೆ ತೆರೆದಿರುತ್ತಾ ತೆರೆದಿರುತ್ತೆ ತೆರೆದಿದೆಯಾ ತೆಗೆದಿರುತ್ತಾ ತೆಗೆದಿರುತ್ತೆ ತೆರೆಯುತ್ತೀರಾ ತೆಗೆಯುತ್ತೀರಾ ತೆಗೀತೀರಾ ತೆಗಿತೀರಾ ಮುಚ್ಚುತ್ತೀರಾ ಮುಚ್ಚಿರುತ್ತಾ ಮುಚ್ತೀರಾ ರಜೆ ರಜಾ ರಜೆನಾ ಭಾನುವಾರ ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ"))
_BESIDE = (("है क्या कब कितने तक से को की का के आज कल परसों रात दोपहर अभी बंद ओपन रहता रहती रहते रहेगा रहेगी रहेंगे होता होती होगा होगी आप आपकी आपका आपके भी में जी नमस्ते दिन और किस साढ़े सवा पौने डेढ़ ढाई पर्सों=परसों आना आऊँ आऊंगा आऊंगी था थी",
            "ఉంటుందా ఉంటుంది ఉందా ఉంటారా ఓపెన్ రేపు ఈరోజు రోజు ఇవాళ ఎల్లుండి ఇప్పుడు ఎప్పుడు ఎన్ని వరకు నుంచి రాత్రి మధ్యాహ్నం మీ మీరు అండీ నమస్కారం",
            "ಇರುತ್ತಾ ಇರುತ್ತೆ ಇರುತ್ತದೆ ಇರತ್ತಾ ಇರುತ್ತದಾ ಇದೆಯಾ ಇದ್ಯಾ ಇದೆ ಇರ್ತೀರಾ ಓಪನ್ ಬಂದ್ ಇವತ್ತು ಇಂದು ನಾಳೆ ನಾಡಿದ್ದು ಈಗ ಇವಾಗ ರಾತ್ರಿ ಮಧ್ಯಾಹ್ನ ಎಷ್ಟು ಎಷ್ಟೊತ್ತಿಗೆ ಯಾವಾಗ ನಿಮ್ಮ ನೀವು ವರೆಗೆ ತನಕ ನಮಸ್ಕಾರ"))


def _by_sound(lists: tuple[str, ...]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for words in lists:
        table: dict[str, str] = {}
        for w in unicodedata.normalize("NFC", words).split():
            heard, _, meant = w.partition("=")   # (heard=meant: another way it is written)
            table.setdefault(sound(heard), meant or heard)
        out.append(table)
    return out


_SURE_OF, _BESIDE_OF = _by_sound(_SURE), _by_sound(_BESIDE)
_CLOCK = re.compile(unicodedata.normalize("NFC", "^(?:बजे|గంటల|ಗಂಟೆ)"))


def own_letters(text: str, numbers: dict[str, str], keep: Callable[[str], bool]) -> str:
    """The text (NFC) with the words of a question about the hours in the letters of their own language. `numbers`: the hours in words, of every language."""
    found = list(_LETTERS.finditer(text))
    strange = [m[0] for m in found if not keep(m[0])]   # words that mean nothing in the letters they stand in
    homes = {i for m in found for i in range(3) if i != _block(m[0]) and sound(m[0]) in _SURE_OF[i] and (m[0] in strange or any(i != _block(w) and sound(w) in _BESIDE_OF[i] for w in strange))}   # ("అంగడి" is Telugu too)
    if not homes:
        return text
    hours = {sound(w): n for w, n in numbers.items() if not w.isascii() and " " not in w}
    out, at = "", 0
    words: list[tuple[int, int, str, str]] = []   # (from, to, as heard, as it is read)
    for m in found:
        word = m[0]
        others = [i for i in sorted(homes) if i != _block(word)]
        new = next((table[i][sound(word)] for table in (_SURE_OF, _BESIDE_OF) for i in others if sound(word) in table[i]), word)
        sure = any(sound(word) in _SURE_OF[i] for i in others)
        words.append((m.start(), m.end(), word, new if sure or not keep(word) else word))
    for n, (start, end, word, new) in enumerate(words):
        behind = words[n + 1] if n + 1 < len(words) else None
        if behind and behind[2] != behind[3] and _CLOCK.match(behind[3]) and not text[end:behind[0]].strip() and sound(word) in hours:
            new = hours[sound(word)]   # "సాత్ బజే": 7 बजे
        out += text[at:start] + new
        at = end
    return out + text[at:]
