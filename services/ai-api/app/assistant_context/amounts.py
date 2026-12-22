"""The numbers a short piece of the owner's words STATES, for the first setup's checks (app/assistant_context/setup.py): digits (of any of our scripts, "1,500", "12000", "1.5") and number words in English, Telugu,
Hindi and Kannada ("five hundred", "ఐదు వందల", "पाँच सौ", "ಐನೂರು"), with their multipliers (k, hundred, thousand, lakh, crore and their Telugu, Hindi and Kannada words: "1 లక్ష", "लाख", "ಲಕ್ಷ").

Strict by design: a number is taken WHOLE ("500" is not inside "1,500"), and a number with a multiplier is only its multiplied value ("1.5 lakh" states 150000, not 1.5). Pure; no model."""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

_INDIC_DIGITS = {**{chr(0x0966 + i): str(i) for i in range(10)}, **{chr(0x0C66 + i): str(i) for i in range(10)}, **{chr(0x0CE6 + i): str(i) for i in range(10)}}   # Devanagari, Telugu, Kannada

SMALL: dict[str, int] = {
    # English
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    # Telugu
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "అయిదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "ఇరవై": 20, "ముప్పై": 30, "నలభై": 40, "యాభై": 50,
    "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90,
    # Hindi
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "बीस": 20, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70,
    "अस्सी": 80, "नब्बे": 90,
    # Kannada
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10, "ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40, "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60,
    "ಎಪ್ಪತ್ತು": 70, "ಎಂಬತ್ತು": 80, "ತೊಂಬತ್ತು": 90,
}
# whole words that are a hundreds number by themselves (Kannada and Telugu join them)
HUNDREDS: dict[str, int] = {
    "ನೂರು": 100, "ಇನ್ನೂರು": 200, "ಮುನ್ನೂರು": 300, "ನಾನೂರು": 400, "ಐನೂರು": 500, "ಆರುನೂರು": 600, "ಏಳುನೂರು": 700, "ಎಂಟುನೂರು": 800, "ಒಂಬೈನೂರು": 900,
    "నూరు": 100, "నూట": 100, "వంద": 100, "వందలు": 100, "వందల": 100,
}
HUNDRED_WORDS = ("hundred", "sau", "सौ", "వంద", "వందలు", "వందల", "ನೂರು", "ನೂರ")
# the multipliers; an Indic word may carry a case ending ("లక్షల", "ಲಕ್ಷದ"), so those match by their stem
BIG_EXACT: dict[str, int] = {"k": 1000, "thousand": 1000, "hazar": 1000, "hazaar": 1000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "crore": 10**7, "crores": 10**7, "cr": 10**7, "వెయ్యి": 1000, "వేలు": 1000, "వేల": 1000}
BIG_STEMS: tuple[tuple[str, int], ...] = (("हज़ार", 1000), ("हजार", 1000), ("ಸಾವಿರ", 1000), ("లక్ష", 100_000), ("लाख", 100_000), ("ಲಕ್ಷ", 100_000), ("కోటి", 10**7), ("కోట్ల", 10**7), ("करोड़", 10**7), ("करोड", 10**7), ("ಕೋಟಿ", 10**7))
FILLERS = ("and", "a", "an")
_LETTER = r"(?:[^\W\d_]|[\u0900-\u0963\u0970-\u0c65\u0c70-\u0ce5\u0cf0-\u0dff\u200c\u200d])"   # a letter, or an Indic vowel sign or mark (not a word character to `re`)
_TOKEN = re.compile(r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?|" + _LETTER + r"+|\S", re.UNICODE)


def ascii_digits(text: str) -> str:
    return "".join(_INDIC_DIGITS.get(c, c) for c in text)


def _prepare(text: str) -> str:
    text = ascii_digits(unicodedata.normalize("NFC", text))
    # a word written onto a number, either side ("Rs.450", "450rs", "500నుంచి", "5k") is two tokens
    text = re.sub(r"(?<=" + _LETTER + r")\.?(?=\d)", " ", text)
    return re.sub(r"(?<=\d)(?=" + _LETTER + ")", " ", text)


def _big(word: str) -> int | None:
    w = word.casefold()
    if w in BIG_EXACT:
        return BIG_EXACT[w]
    return next((value for stem, value in BIG_STEMS if w.startswith(stem)), None)


def _small(word: str) -> int | None:
    w = word.casefold()
    if w in SMALL:
        return SMALL[w]
    for hundred in HUNDRED_WORDS:   # "ఐదువందలు": a small number joined to its hundred
        if w.endswith(hundred) and w[: -len(hundred)] in SMALL:
            return SMALL[w[: -len(hundred)]] * 100
    return None


def numbers_said(text: str) -> set[Decimal]:
    """Every number the words state (see the module's doc)."""
    out: set[Decimal] = set()
    total, current, seen, digit_open = Decimal(0), Decimal(0), False, False

    def flush() -> None:
        nonlocal total, current, seen, digit_open
        if seen:
            out.add(total + current)
        total, current, seen, digit_open = Decimal(0), Decimal(0), False, False

    for token in _TOKEN.findall(_prepare(text)):
        low = token.casefold()
        if token[0].isdigit():
            if digit_open or current:
                flush()
            try:
                current += Decimal(token.replace(",", ""))
            except InvalidOperation:
                flush()
                continue
            seen, digit_open = True, True
        elif (low in HUNDRED_WORDS or low in HUNDREDS) and current and HUNDREDS.get(low, 100) == 100:   # "ఐదు వందల", "5 hundred": times a hundred
            current, seen, digit_open = current * 100, True, False
        elif low in HUNDREDS or low in HUNDRED_WORDS:   # a hundreds word by itself, or after a thousand ("ಎರಡು ಸಾವಿರದ ಐನೂರು")
            if digit_open:
                flush()
            current, seen = current + HUNDREDS.get(low, 100), True
        elif (big := _big(low)) is not None and (seen or not low.isascii() or low not in ("k", "cr")):
            total, current, seen, digit_open = total + (current or Decimal(1)) * big, Decimal(0), True, False
        elif (small := _small(low)) is not None:
            if digit_open:
                flush()
            current, seen = current + small, True
        elif low in FILLERS:
            continue
        else:
            flush()
    flush()
    return out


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
