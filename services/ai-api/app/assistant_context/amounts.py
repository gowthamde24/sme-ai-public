"""The numbers a short piece of the owner's words STATES, for the first setup's checks (app/assistant_context/setup.py): digits (of any of our scripts, "1,500", "12000", "1.5") and number words in English, Telugu,
Hindi and Kannada ("five hundred", "పన్నెండు వందలు", "पच्चीस", "ढाई सौ", "ಇಪ್ಪತ್ತೈದು", "ಎರಡೂವರೆ ಸಾವಿರ"), with their multipliers (k, hundred, thousand, lakh, crore and their Telugu, Hindi and Kannada words).
Also which amount (or range) stands NEXT to an item's name ("shirts 450 pants 900": shirts 450, pants 900; "saree 500 నుంచి 1500 వరకు": a range).

Strict by design:
  * a number is taken WHOLE ("500" is not inside "1,500"), and a number with a multiplier is only its multiplied value ("1.5 lakh" states 150000, not 1.5);
  * an amount that cannot be read FULLY is UNREADABLE, never a smaller amount: a word we do not know right before a multiplier ("सवा सौ", or any unknown word before "వందలు") or a fraction word we do not
    read (quarter forms) makes that whole amount unreadable, and the value that needed it is dropped.
Pure; no model."""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_INDIC_DIGITS = {**{chr(0x0966 + i): str(i) for i in range(10)}, **{chr(0x0C66 + i): str(i) for i in range(10)}, **{chr(0x0CE6 + i): str(i) for i in range(10)}}   # Devanagari, Telugu, Kannada


def key(word: str) -> str:
    """The form a word is looked up by: NFC, case folded, without the Devanagari nukta and joiners, chandrabindu as anusvara (spellings differ: पाँच / पांच, अड़तीस / अडतीस)."""
    w = unicodedata.normalize("NFC", word).casefold()
    w = unicodedata.normalize("NFD", w).replace("\u093c", "")
    return unicodedata.normalize("NFC", w).replace("\u0901", "\u0902").replace("\u200c", "").replace("\u200d", "")


_EN = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_TE_ONES = {"ఒకటి": 1, "ఒక": 1, "ఒక్క": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "అయిదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9}
_TE_TEENS = {"పది": 10, "పదకొండు": 11, "పన్నెండు": 12, "పదమూడు": 13, "పద్నాలుగు": 14, "పదునాలుగు": 14, "పదిహేను": 15, "పదైదు": 15, "పదహారు": 16, "పదిహారు": 16, "పదిహేడు": 17, "పదేడు": 17,
             "పద్దెనిమిది": 18, "పదెనిమిది": 18, "పందొమ్మిది": 19, "పంతొమ్మిది": 19}
_TE_TENS = {"ఇరవై": 20, "ఇరువై": 20, "ఇరవయ్యి": 20, "ముప్పై": 30, "ముప్పది": 30, "ముప్ఫై": 30, "నలభై": 40, "నలబై": 40, "నలభయ్యి": 40, "యాభై": 50, "యాబై": 50, "ఏభై": 50, "అరవై": 60, "అరవయ్యి": 60,
            "డెబ్బై": 70, "డెబ్భై": 70, "ఎనభై": 80, "ఎనబై": 80, "తొంభై": 90, "తొంబై": 90}
_HI = {
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "छह": 6, "छः": 6, "छे": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20,
    "इक्कीस": 21, "बाईस": 22, "तेईस": 23, "चौबीस": 24, "पच्चीस": 25, "छब्बीस": 26, "सत्ताईस": 27, "अट्ठाईस": 28, "अठाईस": 28, "उनतीस": 29, "तीस": 30,
    "इकतीस": 31, "बत्तीस": 32, "तैंतीस": 33, "चौंतीस": 34, "पैंतीस": 35, "छत्तीस": 36, "सैंतीस": 37, "अड़तीस": 38, "उनतालीस": 39, "चालीस": 40,
    "इकतालीस": 41, "बयालीस": 42, "तैंतालीस": 43, "चवालीस": 44, "चौवालीस": 44, "पैंतालीस": 45, "छियालीस": 46, "सैंतालीस": 47, "अड़तालीस": 48, "उनचास": 49, "पचास": 50,
    "इक्यावन": 51, "बावन": 52, "तिरपन": 53, "तिरेपन": 53, "चौवन": 54, "चौव्वन": 54, "पचपन": 55, "छप्पन": 56, "सत्तावन": 57, "अट्ठावन": 58, "उनसठ": 59, "साठ": 60,
    "इकसठ": 61, "बासठ": 62, "तिरसठ": 63, "तिरेसठ": 63, "चौंसठ": 64, "पैंसठ": 65, "छियासठ": 66, "सड़सठ": 67, "सरसठ": 67, "अड़सठ": 68, "उनहत्तर": 69, "सत्तर": 70,
    "इकहत्तर": 71, "बहत्तर": 72, "तिहत्तर": 73, "चौहत्तर": 74, "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78, "उनासी": 79, "उन्यासी": 79, "अस्सी": 80,
    "इक्यासी": 81, "बयासी": 82, "तिरासी": 83, "चौरासी": 84, "पचासी": 85, "छियासी": 86, "सत्तासी": 87, "अठासी": 88, "नवासी": 89, "नब्बे": 90,
    "इक्यानवे": 91, "बानवे": 92, "तिरानवे": 93, "चौरानवे": 94, "पचानवे": 95, "पंचानवे": 95, "छियानवे": 96, "सत्तानवे": 97, "अट्ठानवे": 98, "निन्यानवे": 99,
}
_KN_ONES = {"ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9}
_KN_TEENS = {"ಹತ್ತು": 10, "ಹನ್ನೊಂದು": 11, "ಹನ್ನೆರಡು": 12, "ಹದಿಮೂರು": 13, "ಹದಿನಾಲ್ಕು": 14, "ಹದಿನೈದು": 15, "ಹದಿನಾರು": 16, "ಹದಿನೇಳು": 17, "ಹದಿನೆಂಟು": 18, "ಹತ್ತೊಂಬತ್ತು": 19}
_KN_TENS = {"ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40, "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60, "ಎಪ್ಪತ್ತು": 70, "ಎಂಬತ್ತು": 80, "ತೊಂಬತ್ತು": 90}
_KN_SIGN = {"ಒ": "ೊ", "ಎ": "ೆ", "ಐ": "ೈ", "ಆ": "ಾ", "ಏ": "ೇ"}   # a Kannada ones word that starts with a vowel joins its tens with the vowel's sign (ಇಪ್ಪತ್ತೈದು = 25)


def _kannada_compounds() -> dict[str, int]:
    out: dict[str, int] = {}
    for tens, t in _KN_TENS.items():
        for ones, o in _KN_ONES.items():
            if ones[0] in _KN_SIGN:
                out[tens[:-1] + _KN_SIGN[ones[0]] + ones[1:]] = t + o   # ಇಪ್ಪತ್ತ + ೈದು
            else:
                out[tens[:-2] + ones] = t + o                           # ಇಪ್ಪತ್ + ಮೂರು
    return out


SMALL: dict[str, Decimal] = {key(k): Decimal(v) for d in (_EN, _TE_ONES, _TE_TEENS, _TE_TENS, _HI, _KN_ONES, _KN_TEENS, _KN_TENS, _kannada_compounds()) for k, v in d.items()}
SMALL.update({key(k): Decimal(v) for k, v in {"डेढ़": "1.5", "ढाई": "2.5", "అర": "0.5", "ಅರ್ಧ": "0.5"}.items()})
_TE_HALF, _KN_HALF = "న్నర", "ೂವರೆ"   # రెండు -> రెండున్నర (2.5); ಎರಡು -> ಎರಡೂವರೆ (2.5)
HALF_NEXT = {key("साढ़े"), key("साढे")}   # साढ़े तीन = 3.5
UNREADABLE = {key(w) for w in ("सवा", "पौने", "పావు", "ముప్పావు", "ಕಾಲು", "ಮುಕ್ಕಾಲು", "quarter")}   # fractions we do not read: the amount they belong to is unreadable
# whole words that are a hundreds number by themselves (Kannada and Telugu join them), with their oblique forms
_HUNDREDS = {"ನೂರು": 100, "ಇನ್ನೂರು": 200, "ಮುನ್ನೂರು": 300, "ನಾನೂರು": 400, "ಐನೂರು": 500, "ಆರುನೂರು": 600, "ಏಳುನೂರು": 700, "ಎಂಟುನೂರು": 800, "ಒಂಬೈನೂರು": 900,
             "నూరు": 100, "నూట": 100, "వంద": 100, "వందలు": 100, "వందల": 100}
HUNDREDS: dict[str, int] = {key(k): v for k, v in _HUNDREDS.items()} | {key(k[:-1]): v for k, v in _HUNDREDS.items() if k.endswith("ು")}
HUNDRED_WORDS = {key(w) for w in ("hundred", "hundreds", "sau", "सौ", "వంద", "వందలు", "వందల", "ನೂರು", "ನೂರ")}
BIG_EXACT: dict[str, int] = {"k": 1000, "thousand": 1000, "hazar": 1000, "hazaar": 1000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "crore": 10**7, "crores": 10**7, "cr": 10**7,
                             key("వెయ్యి"): 1000, key("వేలు"): 1000, key("వేల"): 1000}
BIG_STEMS: tuple[tuple[str, int], ...] = tuple((key(s), v) for s, v in (("हज़ार", 1000), ("हजार", 1000), ("ಸಾವಿರ", 1000), ("లక్ష", 100_000), ("लाख", 100_000), ("ಲಕ್ಷ", 100_000), ("కోటి", 10**7), ("కోట్ల", 10**7), ("करोड़", 10**7), ("ಕೋಟಿ", 10**7)))
FILLERS = {"and", "a", "an"}
# words that may stand right before a multiplier without making it unreadable (currency, "from", "to", "about": "500 నుంచి లక్ష వరకు" is 500 to 100000)
SAFE_BEFORE = {key(w) for w in ("rs", "inr", "rupees", "rupee", "from", "to", "upto", "up", "between", "about", "around", "approx", "only", "per", "or", "రూ", "రూపాయలు", "రూపాయల", "నుంచి", "నుండి", "వరకు",
                                "దాకా", "లేదా", "रु", "रुपये", "रुपए", "रुपया", "से", "तक", "लगभग", "या", "ರೂ", "ರೂಪಾಯಿ", "ರಿಂದ", "ವರೆಗೆ", "ಸುಮಾರು", "ಅಥವಾ")}
RANGE_WORDS = {key(w) for w in ("to", "-", "–", "—", "~", "నుంచి", "నుండి", "से", "ರಿಂದ")}   # "500 to 1500", "500-1500", "500 నుంచి 1500 వరకు", "500 से 1500 तक", "500 ರಿಂದ 1500 ವರೆಗೆ"
BOUNDARIES = {",", ";", "|", "\n", "•", ".", "!", "?", "/", "।"}

_LETTER = r"(?:[^\W\d_]|[\u0900-\u0963\u0970-\u0c65\u0c70-\u0ce5\u0cf0-\u0dff\u200c\u200d])"   # a letter, or an Indic vowel sign or mark (not a word character to `re`)
_TOKEN = re.compile(r"\n|\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?|" + _LETTER + r"+|[^\s]", re.UNICODE)


def ascii_digits(text: str) -> str:
    return "".join(_INDIC_DIGITS.get(c, c) for c in text)


def _prepare(text: str) -> str:
    text = ascii_digits(unicodedata.normalize("NFC", text))
    # a word written onto a number, either side ("Rs.450", "450rs", "500నుంచి", "5k") is two tokens
    text = re.sub(r"(?<=" + _LETTER + r")\.?(?=\d)", " ", text)
    return re.sub(r"(?<=\d)(?=" + _LETTER + ")", " ", text)


@dataclass(frozen=True)
class Tok:
    key: str
    kind: str   # num | word | punct


@dataclass(frozen=True)
class Span:
    """An amount the words state, tokens [start, end); `value` None = UNREADABLE (never a smaller amount)."""

    start: int
    end: int
    value: Decimal | None


def tokens(text: str) -> list[Tok]:
    out = []
    for t in _TOKEN.findall(_prepare(text)):
        kind = "num" if t[0].isdigit() else ("word" if re.fullmatch(_LETTER + "+", t) else "punct")
        out.append(Tok(key(t), kind))
    return out


def _big(w: str) -> int | None:
    if w in BIG_EXACT:
        return BIG_EXACT[w]
    return next((value for stem, value in BIG_STEMS if w.startswith(stem) and not w[len(stem):].startswith(("\u0c4d", "\u0ccd"))), None)   # (a virama after the stem: లక్ష్మి, ಲಕ್ಷ್ಮಿ, Lakshmi, a name, no lakh)


def _small(w: str) -> Decimal | None:
    if w in SMALL:
        return SMALL[w]
    if w.endswith(_TE_HALF) and w[: -len(_TE_HALF)] in SMALL:
        return SMALL[w[: -len(_TE_HALF)]] + Decimal("0.5")
    if w.endswith(_KN_HALF) and w[: -len(_KN_HALF)] + "ು" in SMALL:
        return SMALL[w[: -len(_KN_HALF)] + "ು"] + Decimal("0.5")
    for tens, t in _TE_TENS.items():   # "ఇరవైఐదు": a Telugu tens word joined to its ones
        if w.startswith(tens) and w[len(tens):] in _TE_ONES:
            return Decimal(t + _TE_ONES[w[len(tens):]])
    for hundred in HUNDRED_WORDS:   # "ఐదువందలు": a small number joined to its hundred
        if w.endswith(hundred) and w[: -len(hundred)] in SMALL:
            return SMALL[w[: -len(hundred)]] * 100
    return None


def spans(toks: list[Tok]) -> list[Span]:
    """The amounts, in order (see the module's doc)."""
    out: list[Span] = []
    total, current, seen, digit_open, bad, half, start = Decimal(0), Decimal(0), False, False, False, False, 0

    def flush(end: int) -> None:
        nonlocal total, current, seen, digit_open, bad, half
        if seen or bad:
            out.append(Span(start, end, None if bad or half else total + current))
        total, current, seen, digit_open, bad, half = Decimal(0), Decimal(0), False, False, False, False

    def begin(i: int) -> None:
        nonlocal start
        if not seen and not bad:
            start = i

    for i, tok in enumerate(toks):
        w = tok.key
        prev = toks[i - 1] if i else None
        unknown_before = prev is not None and prev.kind == "word" and prev.key not in SAFE_BEFORE and _small(prev.key) is None and _big(prev.key) is None \
            and prev.key not in HUNDREDS and prev.key not in HUNDRED_WORDS and prev.key not in FILLERS and prev.key not in HALF_NEXT
        if tok.kind == "num":
            if digit_open or current:
                flush(i)
            try:
                value = Decimal(w.replace(",", ""))
            except InvalidOperation:
                flush(i)
                continue
            begin(i)
            current, seen, digit_open = current + value + (Decimal("0.5") if half else 0), True, True
            half = False
        elif w in UNREADABLE:
            begin(i)
            bad = True
        elif w in HALF_NEXT:
            if digit_open:
                flush(i)
            begin(i)
            half = True
        elif (w in HUNDRED_WORDS or w in HUNDREDS) and current and HUNDREDS.get(w, 100) == 100:   # "ఐదు వందల", "5 hundred": times a hundred
            current, seen, digit_open = current * 100, True, False
        elif w in HUNDREDS or w in HUNDRED_WORDS or ((big := _big(w)) is not None and (seen or w not in ("k", "cr"))):
            if w in HUNDREDS or w in HUNDRED_WORDS:
                if digit_open:
                    flush(i)
                begin(i)
                if not seen and unknown_before:   # an unknown word right before it may be a number we cannot read: unreadable, and so is an amount said just before that word
                    bad = True
                    if out and out[-1].end == i - 1:
                        out[-1] = Span(out[-1].start, out[-1].end, None)
                current, seen = current + HUNDREDS.get(w, 100), True
            else:
                begin(i)
                if not seen and unknown_before:
                    bad = True
                    if out and out[-1].end == i - 1:
                        out[-1] = Span(out[-1].start, out[-1].end, None)
                total, current, seen, digit_open = total + (current or Decimal(1)) * big, Decimal(0), True, False   # type: ignore[operator]
        elif (small := _small(w)) is not None:
            if digit_open:
                flush(i)
            begin(i)
            current, seen = current + small + (Decimal("0.5") if half else 0), True
            half = False
        elif w in FILLERS and (seen or bad):
            continue
        else:
            flush(i)
    flush(len(toks))
    return out


def numbers_said(text: str) -> set[Decimal]:
    """Every amount the words state that can be read fully."""
    return {s.value for s in spans(tokens(text)) if s.value is not None}


def _find(name: list[Tok], toks: list[Tok]) -> tuple[int, int] | None:
    """Where the name's words stand in the words, in order and next to each other (punctuation between them is skipped); a word of the name may carry an ending (saree -> sarees, చీర -> చీరలు)."""
    want = [t.key for t in name if t.kind != "punct"]
    if not want:
        return None
    idx = [i for i, t in enumerate(toks) if t.kind != "punct"]
    for j in range(len(idx) - len(want) + 1):
        if all(toks[idx[j + k]].key.startswith(want[k]) for k in range(len(want))):
            return idx[j], idx[j + len(want) - 1]
    return None


def name_in(name: str, words: str) -> bool:
    return _find(tokens(name), tokens(words)) is not None


Said = tuple[str, Decimal, Decimal]   # ("exact", v, v) | ("range", low, high) | ("unreadable", 0, 0)


def _read_at(toks: list[Tok], amounts: list[Span], k: int, stop: int) -> Said:
    first = amounts[k]
    if first.value is None:
        return ("unreadable", Decimal(0), Decimal(0))
    if first.end < stop and toks[first.end].key in RANGE_WORDS and k + 1 < len(amounts) and amounts[k + 1].start == first.end + 1 and amounts[k + 1].start < stop:
        second = amounts[k + 1].value
        if second is None:
            return ("unreadable", Decimal(0), Decimal(0))
        return ("range", first.value, second) if first.value != second else ("exact", second, second)
    return ("exact", first.value, first.value)


def amount_for(name: str, words: str) -> Said | None:
    """The amount (or range) NEXT to the item in the words: in the item's own clause, the first amount after its name, or one that opens the clause before the name ("₹450 cotton saree"). None: the name
    is not in the words, or no amount stands next to it."""
    toks = tokens(words)
    where = _find(tokens(name), toks)
    if where is None:
        return None
    first, last = where
    begin = max((i for i in range(first) if toks[i].key in BOUNDARIES), default=-1) + 1
    stop = next((i for i in range(last + 1, len(toks)) if toks[i].key in BOUNDARIES), len(toks))
    amounts = spans(toks)
    after = [k for k, s in enumerate(amounts) if last < s.start < stop]
    if after:
        return _read_at(toks, amounts, after[0], stop)
    before = [k for k, s in enumerate(amounts) if s.start >= begin and s.end <= first]
    if before and all(t.kind == "punct" or t.key in SAFE_BEFORE for t in toks[begin:amounts[before[0]].start]):
        return _read_at(toks, amounts, before[0], first)
    return None


def times_said(hhmm: str, text: str) -> bool:
    """An opening or closing time is stated in the words: "20:30", "8:30", "8.30", "8 30", or for a whole hour "20", "8", "8 pm", "eight". The hour may be said on a 12-hour clock."""
    try:
        hour, minute = (int(x) for x in hhmm.split(":"))
    except ValueError:
        return False
    flat = ascii_digits(unicodedata.normalize("NFC", text))
    pairs = {(int(h), int(m)) for h, m in re.findall(r"(?<!\d)(\d{1,2})\s*[:.]\s*(\d{2})(?!\d)", flat)}
    numbers = numbers_said(re.sub(r"(?<=\d)\s*[:.]\s*(?=\d{2}(?!\d))", " ", flat))
    hours = {hour, hour % 12 or 12}
    if minute == 0:
        return any((h, 0) in pairs or Decimal(h) in numbers for h in hours)
    return any((h, minute) in pairs or (Decimal(h) in numbers and Decimal(minute) in numbers) for h in hours)
