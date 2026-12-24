"""Clock times in spoken words, both ways (24 Dec 2026): WRITING one ("20:30" -> "రాత్రి ఎనిమిదిన్నర", "रात साढ़े आठ बजे", "ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆ", "8:30 in the evening") and READING the ones a sentence holds, in digits or
words. The model turned 10:30 into "పది గంటల నలభై ఐదు నిమిషాలు" on its own; the call now gets the words ready made. Pure. The te, hi and kn words are DRAFTS for a native reader.

A time is compared on the twelve-hour clock (minutes modulo 720): "ten thirty" is 630 in the morning and at night, because a voice often leaves the part of the day out."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

LANGUAGES = ("en", "te", "hi", "kn")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


# ------------------------------------------------------------------------------------------------ number words, 1 to 59
_TE_ONES = ("", "ఒకటి", "రెండు", "మూడు", "నాలుగు", "ఐదు", "ఆరు", "ఏడు", "ఎనిమిది", "తొమ్మిది", "పది", "పదకొండు", "పన్నెండు", "పదమూడు", "పద్నాలుగు", "పదిహేను", "పదహారు", "పదిహేడు", "పద్దెనిమిది", "పందొమ్మిది")
_TE_TENS = ("", "", "ఇరవై", "ముప్పై", "నలభై", "యాభై")
_KN_ONES = ("", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು", "ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು", "ಹದಿನೈದು", "ಹದಿನಾರು", "ಹದಿನೇಳು", "ಹದಿನೆಂಟು", "ಹತ್ತೊಂಬತ್ತು")
_KN_TENS = ("", "", "ಇಪ್ಪತ್ತು", "ಮೂವತ್ತು", "ನಲವತ್ತು", "ಐವತ್ತು")
_KN_TENS_JOIN = ("", "", "ಇಪ್ಪತ್ತ", "ಮೂವತ್ತ", "ನಲವತ್ತ", "ಐವತ್ತ")
_KN_JOIN = {1: "ೊಂದು", 2: "ೆರಡು", 3: "ಮೂರು", 4: "ನಾಲ್ಕು", 5: "ೈದು", 6: "ಾರು", 7: "ೇಳು", 8: "ೆಂಟು", 9: "ೊಂಬತ್ತು"}   # ಇಪ್ಪತ್ತೈದು, ಇಪ್ಪತ್ತಮೂರು
_HI = ("", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ", "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस", "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस", "तीस",
       "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस", "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास", "पचास", "इक्यावन", "बावन", "तिरपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ")
_EN_ONES = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
_EN_TENS = ("", "", "twenty", "thirty", "forty", "fifty")


def number(n: int, language: str) -> str:
    """1 to 59 in words."""
    if language == "hi":
        return nfc(_HI[n])
    ones, tens = {"te": (_TE_ONES, _TE_TENS), "kn": (_KN_ONES, _KN_TENS)}.get(language, (_EN_ONES, _EN_TENS))
    if n < 20:
        return ones[n]
    ten, one = divmod(n, 10)
    if not one:
        return tens[ten]
    if language == "kn":
        return (_KN_TENS_JOIN[ten] + _KN_JOIN[one]) if one in (3, 4) else _KN_TENS_JOIN[ten] + _KN_JOIN[one]
    return f"{tens[ten]} {ones[one]}"


_TE_HALF = tuple(h[:-1] + "ున్నర" if h.endswith("ు") else h + "న్నర" for h in _TE_ONES[1:13])   # రెండున్నర, పదిన్నర, ఒకటిన్నర
_KN_STEM = tuple(h[:-1] for h in _KN_ONES[1:13])   # ಹತ್ತು -> ಹತ್ತ + ೂವರೆ
_KN_HALF, _KN_QUARTER, _KN_THREE_Q = (tuple(s + end for s in _KN_STEM) for end in ("ೂವರೆ", "ೂಕಾಲು", "ೂಮುಕ್ಕಾಲು"))


# ------------------------------------------------------------------------------------------------ writing
_PARTS = {   # the part of the day from this minute on
    "en": ((0, "at night"), (240, "in the morning"), (720, "in the afternoon"), (1020, "in the evening"), (1260, "at night")),
    "te": ((0, "రాత్రి"), (240, "ఉదయం"), (720, "మధ్యాహ్నం"), (960, "సాయంత్రం"), (1140, "రాత్రి")),
    "hi": ((0, "रात"), (240, "सुबह"), (720, "दोपहर"), (960, "शाम"), (1200, "रात")),
    "kn": ((0, "ರಾತ್ರಿ"), (240, "ಬೆಳಿಗ್ಗೆ"), (720, "ಮಧ್ಯಾಹ್ನ"), (960, "ಸಂಜೆ"), (1200, "ರಾತ್ರಿ")),
}


def _part(minute: int, language: str) -> str:
    return nfc([word for start, word in _PARTS[language] if start <= minute % 1440][-1])


def _split(minute: int) -> tuple[int, int]:
    return (minute // 60) % 12 or 12, minute % 60


def _te(h: int, m: int, tail: str) -> str:
    if m == 0:
        return ("ఒంటి గంట" if h == 1 else f"{number(h, 'te')} గంటల") + f" {tail}"
    if m == 30:
        return f"{_TE_HALF[h - 1]} {tail}"
    if m < 10:   # "పది ఐదు" could be fifteen: said in full
        return f"{'ఒంటి గంట' if h == 1 else number(h, 'te') + ' గంటల'} {'ఒక నిమిషం' if m == 1 else number(m, 'te') + ' నిమిషాల'} {tail}"
    return f"{number(h, 'te')} {number(m, 'te')} {tail}"


def _hi(h: int, m: int, tail: str) -> str:
    after = number(h % 12 + 1, "hi")
    said = {0: f"{number(h, 'hi')} बजे", 15: f"सवा {number(h, 'hi')} बजे", 30: {1: "डेढ़ बजे", 2: "ढाई बजे"}.get(h, f"साढ़े {number(h, 'hi')} बजे"), 45: f"पौने {after} बजे"}.get(m) or f"{number(h, 'hi')} बजकर {number(m, 'hi')} मिनट"
    return nfc(f"{said} {tail}")


def _kn(h: int, m: int, tail: str) -> str:
    whole = {0: _KN_ONES[h], 15: _KN_QUARTER[h - 1], 30: _KN_HALF[h - 1], 45: _KN_THREE_Q[h - 1]}.get(m)
    end = "ಯಿಂದ" if tail == "from" else "ವರೆಗೆ"
    return f"{whole} ಗಂಟೆ{end}" if whole else f"{_KN_ONES[h]} ಗಂಟೆ {number(m, 'kn')} ನಿಮಿಷ" + ("ದಿಂದ" if tail == "from" else "ದವರೆಗೆ")


def span(start: int, end: int, language: str) -> str:
    """"from 10:30 to 20:30" as a person says it: "ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు"."""
    (h1, m1), (h2, m2) = _split(start), _split(end)
    p1, p2 = _part(start, language), _part(end, language)
    if language == "te":
        return f"{p1} {_te(h1, m1, 'నుంచి')} {p2} {_te(h2, m2, 'వరకు')}"
    if language == "hi":
        return f"{p1} {_hi(h1, m1, 'से')} {p2} {_hi(h2, m2, 'तक')}"
    if language == "kn":
        return f"{p1} {_kn(h1, m1, 'from')} {p2} {_kn(h2, m2, 'to')}"

    def en(minute: int, h: int, m: int, part: str) -> str:
        return "12 noon" if minute == 720 else "midnight" if minute % 1440 == 0 else f"{h}{f':{m:02d}' if m else ''} {part}"

    return f"from {en(start, h1, m1, p1)} to {en(end, h2, m2, p2)}"


# ------------------------------------------------------------------------------------------------ reading
@dataclass(frozen=True)
class Time:
    start: int          # where it begins in the (NFC) text, its part of the day included
    end: int            # where it ends, "నుంచి" / "se" / "from" not included
    minute: int         # on the twelve-hour clock, 0 to 719 (twelve o'clock is 0)
    role: str           # "from", "to" or "at"
    clear: bool = True  # said as a clock time (a clock word, a part of the day, 10:30, half past ..), not only a number or "పదిన్నర" beside "from" or "until"


_LET = r"[\w\u0900-\u0DFF]"   # a letter or a vowel sign: a word of these scripts is never cut at a sign
_B, _E = rf"(?<!{_LET})", rf"(?!{_LET})"


def _alt(words: dict[str, int]) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


def _numbers(language: str, top: int) -> dict[str, int]:
    return {number(n, language): n for n in range(1, top + 1)}


_TE_H = {**_numbers("te", 12), "ఒంటి": 1, "అయిదు": 5, "తొమ్మిద": 9}
_TE_HALVES = {w: i + 1 for i, w in enumerate(_TE_HALF)} | {"ఒంటిన్నర": 1, "అయిదున్నర": 5}
_TE_M = {**_numbers("te", 59), "ఒక": 1, "యాబై": 50}
_KN_H = {**_numbers("kn", 12), **{s + "ರ": i + 1 for i, s in enumerate(_KN_STEM)}, "ಒಂಭತ್ತು": 9}   # ಹತ್ತರಿಂದ, ಎಂಟರವರೆಗೆ
_KN_PARTS = {w: (i + 1) * 60 + m for m, words in ((30, _KN_HALF), (15, _KN_QUARTER), (45, _KN_THREE_Q)) for i, w in enumerate(words)}
_KN_PARTS |= {w.replace("ೂಕಾಲು", "ೂ ಕಾಲು").replace("ೂಮುಕ್ಕಾಲು", "ೂ ಮುಕ್ಕಾಲು"): v for w, v in _KN_PARTS.items()}
_KN_M = _numbers("kn", 59)
_HI_H = {**_numbers("hi", 12), "पांच": 5, "छः": 6, "छ": 6, "छै": 6, "ग्यारा": 11, "बारा": 12}
_HI_M = {**_numbers("hi", 59), "पांच": 5, "पन्द्रह": 15}
_EN_H = _numbers("en", 12)
_EN_M = {**{f"{number(n, 'en')}": n for n in range(10, 60)}, **{number(n, "en").replace(" ", "-"): n for n in range(21, 60)}, **{f"oh {number(n, 'en')}": n for n in range(1, 10)}}
_DIGITS = r"(?:[01]?\d|2[0-4])"
_HM = rf"(?P<dh>{_DIGITS})[:.](?P<dm>[0-5]\d)(?!\d)"
_AMPM = r"(?:\s*(?:a\.?m\b\.?|p\.?m\b\.?))"
_PART = {
    "te": r"(?:ఉదయం|ఉదయాన్నే|పొద్దున్నే|పొద్దున|తెల్లవారుజామున|మధ్యాహ్నం|సాయంత్రం|సాయంకాలం|రాత్రి)",
    "hi": r"(?:सुबह|सवेरे|सबेरे|दोपहर|शाम|रात)(?:\s+(?:को|के|में))?",
    "kn": r"(?:ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಬೆಳಗಿನ|ಮಧ್ಯಾಹ್ನ|ಸಂಜೆ|ಸಾಯಂಕಾಲ|ರಾತ್ರಿ)",
    "en": r"(?:in the (?:morning|afternoon|evening)|at night|o'?\s?clock|noon)",
}
_FROM = {"te": re.compile(rf"\s*(?:నుంచి|నుండి|నించి){_LET}*"), "hi": re.compile(rf"\s*से{_E}"), "kn": re.compile(rf"\s*(?:ಯಿಂದ|ರಿಂದ|ದಿಂದ|ನಿಂದ|ಇಂದ|ಿಂದ){_E}")}
_TO = {"te": re.compile(rf"\s*(?:వరకు|వరకూ|దాకా){_LET}*"), "hi": re.compile(rf"\s*तक{_E}"), "kn": re.compile(r"\s*[ರಯದ]?\s*(?:ವರೆಗ|ವರೆಗೆ|ತನಕ)")}
_READ = {
    "te": re.compile(rf"{_B}(?:(?P<part>{_PART['te']})\s+)?(?:{_HM}(?P<ap>{_AMPM})?|(?P<half>{_alt(_TE_HALVES)})|(?P<h>{_alt(_TE_H)}|{_DIGITS})(?!\d)(?:\s*(?P<clock>గంట(?:ల(?:కు|కి|కే)?|కు|కి|కే)?)(?!లు|[\u0C3E-\u0C56]))?(?:\s*(?P<m>{_alt(_TE_M)}|[0-5]?\d)(?!{_LET}*ున్నర)(?:\s*(?P<mw>నిమిష(?:ాల(?:కు|కి|కే)?|ం)?))?)?)(?P<suf>కు|కి|కే|ికి)?"),
    "kn": re.compile(rf"{_B}(?:(?P<part>{_PART['kn']})\s+)?(?:{_HM}(?P<ap>{_AMPM})?|(?P<half>{_alt(_KN_PARTS)})(?:\s*ಗಂಟೆ(?!ಗಳು)(?:ಗೆ)?)?|(?P<h>{_alt(_KN_H)}|{_DIGITS})(?!\d)(?:\s*(?P<clock>ಗಂಟೆ(?!ಗಳು)(?:ಗೆ)?))?(?:\s*(?P<m>{_alt(_KN_M)}|[0-5]?\d)(?:\s*(?P<mw>ನಿಮಿಷ(?:ಕ್ಕೆ)?))?)?)(?P<suf>ಕ್ಕೆ)?"),
    "hi": re.compile(rf"{_B}(?:(?P<part>{_PART['hi']})\s+)?(?:{_HM}(?P<ap>{_AMPM})?(?:\s*बजे)?|(?P<q>{nfc('साढ़े')}|साढे|सवा|पौने)\s+(?P<qh>{_alt(_HI_H)}|{_DIGITS}){_E}(?:\s*बजे)?|(?P<half>{nfc('डेढ़')}|डेढ|ढाई)(?:\s*बजे)?|(?P<h>{_alt(_HI_H)}|{_DIGITS}){_E}(?:\s*(?P<clock>बजकर\s+(?P<m>{_alt(_HI_M)}|[0-5]?\d)\s*मिनट|बजे))?)"),
    "en": re.compile(rf"{_B}(?:{_HM}(?P<ap>{_AMPM})?|(?P<noon>noon|midnight|midday)|(?P<rel>half past|quarter past|quarter to)\s+(?P<rh>{_alt(_EN_H)}|{_DIGITS})|(?P<h>{_alt(_EN_H)}|{_DIGITS})(?!\d)(?:\s+(?P<m>{_alt(_EN_M)}))?(?P<ap2>{_AMPM})?)(?![%\d]){_E}(?:\s*(?P<part>{_PART['en']}))?", re.IGNORECASE),
}
_EN_FROM, _EN_TO, _EN_AT = re.compile(r"\b(?:from|between|since)\s+$", re.IGNORECASE), re.compile(r"(?:\b(?:to|till|until|til|and|through)\s+|[-–]\s*)$", re.IGNORECASE), re.compile(r"\b(?:at|by|around)\s+$", re.IGNORECASE)
_CLOCK_WORD = re.compile(r"గంట(?!లు)|बजे|ಗಂಟೆ(?!ಗಳು)|o'?\s?clock", re.IGNORECASE)
_EN_THEN_TO = re.compile(rf"(?:{_AMPM}|\s*{_PART['en']})?\s*(?:(?:to|till|until)\b|[-–])\s*(?=\w)", re.IGNORECASE)
_EN_BARE_ENDS = re.compile(r"\s*(?:$|[^\w\s]|(?:and|or|to|till|until|on|in|every|from|today|tonight|tomorrow|sharp|during|daily|we|as)\b|[\u0900-\u0DFF])", re.IGNORECASE)
_NOT_A_TIME = re.compile(r"\s*(?:%|percent|hours?\b|days?\b|years?\b|weeks?\b|months?\b|minutes?\b|kms?\b|rupees\b|rs\b|items?\b|pieces?\b|గంటలు|రోజు|సంవత్సర|నెల|వారా|నిమిషాలు|రూపాయ|మంది|వేల|వెయ్యి|వంద|లక్ష|కోట్ల|కోటి|घंट|दिन|साल|महीन|हफ्त|मिनट|रुप|रूप|हज|सौ|लाख|करोड़|ಗಂಟೆಗಳು|ದಿನ|ವರ್ಷ|ತಿಂಗಳ|ವಾರ|ನಿಮಿಷಗಳು|ರೂಪಾಯಿ|ಸಾವಿರ|ನೂರ|ಲಕ್ಷ|ಕೋಟಿ|thousand|hundred|lakh|lac\b|crore|k\b|met(?:er|re)|feet|cm\b)", re.IGNORECASE)


def _value(found: re.Match[str], language: str) -> int | None:
    g = found.groupdict()
    if g.get("dh"):
        return int(g["dh"]) * 60 + int(g["dm"])
    if g.get("noon"):
        return 720
    hours = {"te": _TE_H, "kn": _KN_H, "hi": _HI_H, "en": _EN_H}[language]
    minutes = {"te": _TE_M, "kn": _KN_M, "hi": _HI_M, "en": _EN_M}[language]

    def n(word: str, table: dict[str, int]) -> int:
        return int(word) if word.isdecimal() else table[word.casefold() if language == "en" else word]

    if g.get("rel"):
        return n(g["rh"], hours) * 60 + {"half past": 30, "quarter past": 15, "quarter to": -15}[g["rel"].casefold()]
    if g.get("q"):
        return n(g["qh"], hours) * 60 + {"सवा": 15, "पौने": -15}.get(g["q"], 30)
    if g.get("half"):
        if language == "te":
            return _TE_HALVES[g["half"]] * 60 + 30
        return _KN_PARTS[g["half"]] if language == "kn" else 150 if g["half"] == "ढाई" else 90
    return n(g["h"], hours) * 60 + (n(g["m"], minutes) if g.get("m") else 0) if g.get("h") else None


def _role(text: str, start: int, end: int, language: str) -> tuple[str, bool]:
    """What the words beside a time make of it, and whether they are there at all."""
    for side in (language, *(x for x in _FROM if x != language)):   # (digits are the same in every language: the word beside them says which it is)
        if side in _FROM:
            if _FROM[side].match(text, end):
                return "from", True
            if _TO[side].match(text, end):
                return "to", True
    before = text[:start]
    if _EN_FROM.search(before):
        return "from", True
    if _EN_TO.search(before):
        return "to", True
    return ("from", True) if _EN_THEN_TO.match(text, end) else ("at", bool(_EN_AT.search(before)))


def read(text: str) -> list[Time]:
    """Every clock time in `text` (NFC it first: the positions are those of nfc(text)). A bare number is a time only beside a clock word, a part of the day, am/pm, or a from/until word; a length of time ("రెండు గంటలు", "two hours"), a
    number of days, an amount or a percentage is not one."""
    text = nfc(text)
    out: list[Time] = []
    taken: list[tuple[int, int]] = []
    for language in ("te", "kn", "hi", "en"):
        for found in _READ[language].finditer(text):
            start, end = found.span()
            if any(start < b and a < end for a, b in taken):
                continue
            minute = _value(found, language)
            if minute is None:
                continue
            g = found.groupdict()
            role, marked = _role(text, start, end, language)
            clear = any(g.get(k) for k in ("part", "ap", "ap2", "clock", "mw", "dh", "noon", "rel", "q", "half", "suf"))
            if marked and not clear and language == "en" and not _EN_BARE_ENDS.match(text, end):
                continue   # "up to 6 sarees", "at one place"
            if not (clear or marked) or _NOT_A_TIME.match(text, end):
                continue
            if g.get("dh") and "." in found.group(0) and not (g.get("part") or g.get("ap") or marked):
                continue   # 2.5 is a number
            taken.append((start, end))
            out.append(Time(start, end, minute % 720, role, any(g.get(k) for k in ("part", "ap", "ap2", "clock", "dh", "noon", "rel")) or bool(_CLOCK_WORD.search(found.group(0)) or _CLOCK_WORD.match(text[end:].lstrip()))))
    return sorted(out, key=lambda t: t.start)


_MONEY = re.compile(r"₹|\brs\b|\binr\b|rupee|price|\bcost|thousand|hundred|lakh|\blacs?\b|crore|\d\s*k\b|రూపా|రూ\b|ధర|రేటు|వేల|వెయ్యి|వంద|లక్ష|కోట్ల|కోటి|रुप|रूप|रु\b|दाम|कीमत|हज|सौ|लाख|करोड़|ರೂಪಾ|ರೂ\b|ಬೆಲೆ|ಸಾವಿರ|ನೂರ|ಲಕ್ಷ|ಕೋಟಿ", re.IGNORECASE)


_OPEN_OR_CLOSE = re.compile(r"\bopen|\bclos|తెరి|తెరు|మూస|ఓపెన్|క్లోజ్|खुल|खोल|बंद|ओपन|ತೆರೆ|ತೆಗೆ|ಮುಚ್ಚ|ಓಪನ್|ಬಂದ್", re.IGNORECASE)
_ASKS_A_TIME = re.compile(_OPEN_OR_CLOSE.pattern + r"|\bwhat time|\btimings?\b|\bwhen\b|గంటల|ఎప్పుడు|టైమ|बजे|कब|टाइम|ಗಂಟೆ|ಯಾವಾಗ|ಟೈಮ", re.IGNORECASE)


def asks_a_time(text: str) -> bool:
    return bool(_ASKS_A_TIME.search(nfc(text)))


def without_times(text: str, *, price_asked: bool = False, time_asked: bool = False) -> str:
    """The text for the MONEY check, its clock times taken out: "పదిన్నర" (half past ten) and "half past ten" read like half a lakh there, so a right answer about the hours was replaced by "I will ask the owner" (24 Dec 2026).
    An amount is never hidden from that check: the text stays as it is when it holds any word of money, or when the caller asked for a price and not for a time ("how much?" "పదిన్నర": ten and a half thousand). Otherwise a time goes
    only when it is said as one: with a part of the day or a clock word, or (no price asked) from / until in a sentence about opening or closing."""
    plain = nfc(text)
    if _MONEY.search(plain) or (price_asked and not time_asked):
        return text
    about_hours = not price_asked and bool(_OPEN_OR_CLOSE.search(plain))
    for t in reversed(read(plain)):
        if t.clear or (about_hours and t.role != "at"):
            plain = plain[: t.start] + " " + plain[t.end:]
    return plain


_PREPOSITION = re.compile(r"\b(?:from|between|at|till|until|to)\s+$", re.IGNORECASE)
_UNFINISHED = re.compile(rf"{_B}(?:{_DIGITS}|{_alt(_TE_H)}|{_alt(_KN_H)}|{_alt(_HI_H)}|{_PART['te']}|{_PART['kn']}|{_PART['hi']}|{nfc('साढ़े')}|साढे|सवा|पौने)\s*$")   # what may be the beginning of a time


def cut_before_a_time(buf: str, cut: int, *, shortest: int = 12) -> int:
    """Where to cut a reply that has no mark yet: never inside a stated time ("ఉదయం పది గంటల | నలభై ఐదు నిమిషాల"), but before the first one, so that the voice guard sees the whole time with its sentence. Unchanged when no time is
    being cut, or when it stands near the very start (the first words are never held back)."""
    head = buf[:cut]
    plain = nfc(head)
    times = read(plain)
    unfinished = _UNFINISHED.search(plain)
    at = times[0].start if times else unfinished.start() if unfinished else len(plain)
    if at >= len(plain):
        return cut
    if word := _PREPOSITION.search(plain[:at]):
        at = word.start()
    if plain != head:   # (the letters of the reply as they came may be fewer or more than the normalised ones)
        at = next((i for i in range(len(head) + 1) if len(nfc(head[:i])) >= at), cut)
    return at if at >= shortest and head[at - 1].isspace() else cut
