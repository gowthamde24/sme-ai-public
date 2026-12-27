"""Clock times in spoken words, both ways (24 Dec 2026): WRITING one ("20:30" -> "రాత్రి ఎనిమిదిన్నర", "रात साढ़े आठ बजे", "ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆ", "8:30 in the evening") and READING the ones a sentence holds, in digits or
words. The model turned 10:30 into "పది గంటల నలభై ఐదు నిమిషాలు" on its own; the call now gets the words ready made. Pure. The te, hi and kn words are DRAFTS for a native reader.

A time is compared on the twelve-hour clock (minutes modulo 720): "ten thirty" is 630 in the morning and at night, because a voice often leaves the part of the day out."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

LANGUAGES = ("en", "te", "hi", "kn")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


_DIGITS_OF = {start + n: str(n) for start in (0x0966, 0x0C66, 0x0CE6) for n in range(10)}   # Hindi, Telugu and Kannada figures


def plain(text: str) -> str:
    """NFC, with १० written 10: as long as nfc(text), so a position in one is a position in the other."""
    return nfc(text).translate(_DIGITS_OF)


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


def part_of_day(minute: int, language: str) -> str:
    """The word for the part of the day, for a time written in figures ("ఉదయం 11 గంటలకి")."""
    return _part(minute, language)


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


def at(minute: int, language: str) -> str:
    """"at 20:30" as a person says it: "రాత్రి ఎనిమిదిన్నరకి", "at 8:30 in the evening"."""
    h, m = _split(minute)
    part = _part(minute, language)
    if language == "te":
        if m == 30:
            return f"{part} {_TE_HALF[h - 1]}కి"
        return f"{part} " + (("ఒంటి గంటకి" if h == 1 else f"{number(h, 'te')} గంటలకి") if m == 0 else f"{'ఒంటి గంట' if h == 1 else number(h, 'te') + ' గంటల'} {'ఒక నిమిషానికి' if m == 1 else number(m, 'te') + ' నిమిషాలకి'}")
    if language == "hi":
        return nfc(f"{part} {_hi(h, m, '')}".strip()) + (" पर" if m not in (0, 15, 30, 45) else "")
    if language == "kn":
        whole = {0: _KN_ONES[h], 15: _KN_QUARTER[h - 1], 30: _KN_HALF[h - 1], 45: _KN_THREE_Q[h - 1]}.get(m)
        return f"{part} {whole} ಗಂಟೆಗೆ" if whole else f"{part} {_KN_ONES[h]} ಗಂಟೆ {number(m, 'kn')} ನಿಮಿಷಕ್ಕೆ"
    return "at 12 noon" if minute == 720 else "at midnight" if minute % 1440 == 0 else f"at {h}{f':{m:02d}' if m else ''} {part}"


# ------------------------------------------------------------------------------------------------ reading
@dataclass(frozen=True)
class Time:
    start: int          # where it begins in the (NFC) text, its part of the day included
    end: int            # where it ends, "నుంచి" / "se" / "from" not included
    minute: int         # on the twelve-hour clock, 0 to 719 (twelve o'clock is 0)
    role: str           # "from", "to" or "at"
    half: str = ""      # "am", "pm" or "night" when the part of the day was said
    clear: bool = True  # said as a clock time (a clock word, a part of the day, 10:30, half past ..), not only a number or "పదిన్నర" beside "from" or "until"
    compact: bool = False   # "1030", "0900": figures without a mark, a time only in a sentence about opening or closing

    def on_the_day(self) -> tuple[int, ...]:
        """The minutes of the day it may mean: one when the part of the day was said, else both."""
        if self.half == "am":
            return (self.minute,)
        if self.half == "pm":
            return (self.minute + 720,)
        if self.half == "night":   # "రాత్రి పన్నెండు" is midnight, "at night at 2" is after it
            return (1440, 0) if self.minute < 60 else (self.minute,) if self.minute < 240 else (self.minute + 720,)
        return (self.minute, self.minute + 720, *((1440,) if self.minute == 0 else ()))


_LET = r"[\w\u0900-\u0963\u0966-\u0DFF]"   # (not the danda, which ends a sentence) a letter or a vowel sign: a word of these scripts is never cut at a sign
_B, _E = rf"(?<!{_LET})", rf"(?!{_LET})"


def _alt(words: dict[str, int]) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


def _numbers(language: str, top: int) -> dict[str, int]:
    return {number(n, language): n for n in range(1, top + 1)}


_TE_H = {**_numbers("te", 12), "ఒంటి": 1, "అయిదు": 5, "తొమ్మిద": 9}
_TE_HALVES = {w: (i + 1) * 60 + 30 for i, w in enumerate(_TE_HALF)} | {"ఒంటిన్నర": 90, "అయిదున్నర": 330}
_TE_HALVES |= {w: h * 60 for h, w in enumerate(("రెండింటి", "మూడింటి", "నాలుగింటి", "ఐదింటి", "ఆరింటి", "ఏడింటి", "ఎనిమిదింటి", "తొమ్మిదింటి", "పదింటి", "పదకొండింటి", "పన్నెండింటి"), start=2)} | {"అయిదింటి": 300}   # పదింటికి: "at ten"
# the English numbers as the languages write them (మార్నింగ్ టెన్, नाइन बजे)
_ENGLISH = (("వన్", "టూ", "త్రీ", "ఫోర్", "ఫైవ్", "సిక్స్", "సెవెన్", "ఎయిట్", "నైన్", "టెన్", "లెవెన్", "ట్వెల్వ్"), ("वन", "टू", "थ्री", "फोर", "फाइव", "सिक्स", "सेवन", "एट", "नाइन", "टेन", "इलेवन", "ट्वेल्व"),
            ("ವನ್", "ಟೂ", "ತ್ರೀ", "ಫೋರ್", "ಫೈವ್", "ಸಿಕ್ಸ್", "ಸೆವೆನ್", "ಎಯ್ಟ್", "ನೈನ್", "ಟೆನ್", "ಇಲೆವೆನ್", "ಟ್ವೆಲ್ವ್"))
_TE_H |= {w: i + 1 for i, w in enumerate(_ENGLISH[0])} | {"ఎలెవెన్": 11, "ఎలెవన్": 11, "ఎయిట": 8}
_TE_M = {**_numbers("te", 59), "థర్టీ": 30, "ఫిఫ్టీన్": 15, "ఫార్టీఫైవ్": 45, "ఫార్టీ ఫైవ్": 45, "ఒక": 1, "యాబై": 50}
_KN_H = {**_numbers("kn", 12), **{s + "ರ": i + 1 for i, s in enumerate(_KN_STEM)}, "ಒಂಭತ್ತು": 9, **{w: i + 1 for i, w in enumerate(_ENGLISH[2])}, "ಏಟ್": 8}   # ಹತ್ತರಿಂದ, ಎಂಟರವರೆಗೆ
_KN_PARTS = {w: (i + 1) * 60 + m for m, words in ((30, _KN_HALF), (15, _KN_QUARTER), (45, _KN_THREE_Q)) for i, w in enumerate(words)}
_KN_PARTS |= {w.replace("ೂಕಾಲು", "ೂ ಕಾಲು").replace("ೂಮುಕ್ಕಾಲು", "ೂ ಮುಕ್ಕಾಲು"): v for w, v in _KN_PARTS.items()}
_KN_PARTS |= {s + "ಕ್ಕೆ": (i + 1) * 60 for i, s in enumerate(_KN_STEM) if i > 1}   # ಹತ್ತಕ್ಕೆ: "at ten"
_KN_M = {**_numbers("kn", 59), "ಥರ್ಟಿ": 30, "ಫಿಫ್ಟೀನ್": 15}
_HI_H = {**_numbers("hi", 12), "पांच": 5, "छः": 6, "छ": 6, "छै": 6, "ग्यारा": 11, "बारा": 12, **{w: i + 1 for i, w in enumerate(_ENGLISH[1])}}
_HI_M = {**_numbers("hi", 59), "पांच": 5, "पन्द्रह": 15, "थर्टी": 30}
_EN_H = _numbers("en", 12)
_EN_M = {**{f"{number(n, 'en')}": n for n in range(10, 60)}, **{number(n, "en").replace(" ", "-"): n for n in range(21, 60)}, **{f"oh {number(n, 'en')}": n for n in range(1, 10)}}
_DIGITS = r"(?:[01]?\d|2[0-4])"
_HM = rf"(?P<dh>{_DIGITS})[:.](?P<dm>[0-5]\d)(?!\d)"
_AMPM = r"(?:\s*(?:a\.?m\b\.?|p\.?m\b\.?))"
_PART = {
    "te": r"(?:ఉదయం|ఉదయాన్నే|పొద్దున్నే|పొద్దున|తెల్లవారుజామున|మధ్యాహ్నం|సాయంత్రం|సాయంకాలం|రాత్రి|మార్నింగ్|ఈవెనింగ్|ఈవినింగ్|నైట్|ఆఫ్టర్నూన్|ఆఫ్టర్‌నూన్)",
    "hi": r"(?:सुबह|सवेरे|सबेरे|दोपहर|शाम|रात|मॉर्निंग|ईवनिंग|इवनिंग|नाइट|आफ्टरनून)(?:\s+(?:को|के|में))?",
    "kn": r"(?:ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಬೆಳಗಿನ|ಮಧ್ಯಾಹ್ನ|ಸಂಜೆ|ಸಾಯಂಕಾಲ|ರಾತ್ರಿ|ಮಾರ್ನಿಂಗ್|ಈವ್ನಿಂಗ್|ಈವನಿಂಗ್|ನೈಟ್|ಆಫ್ಟರ್ನೂನ್)",
    "en": r"(?:in the (?:morning|afternoon|evening|night)|(?:this |tomorrow )?(?:morning|evening|afternoon)|at night|tonight|o'?\s?clock|noon)",
}
_FROM = {"te": re.compile(rf"\s*(?:నుంచి|నుండి|నించి|నుంచే|నుండే){_LET}*"), "hi": re.compile(rf"\s*से{_E}"), "kn": re.compile(rf"\s*(?:ಯಿಂದ|ರಿಂದ|ದಿಂದ|ನಿಂದ|ಇಂದ|ಿಂದ){_E}")}
_TO = {"te": re.compile(rf"\s*(?:వరకు|వరకూ|దాకా){_LET}*"), "hi": re.compile(rf"\s*तक{_E}"), "kn": re.compile(r"\s*[ರಯದ]?\s*(?:ವರೆಗ|ವರೆಗೆ|ತನಕ)")}
_READ = {
    "te": re.compile(rf"{_B}(?:(?P<part>{_PART['te']})\s+)?(?:{_HM}(?P<ap>{_AMPM})?|(?P<half>{_alt(_TE_HALVES)})|(?P<h>{_alt(_TE_H)}|{_DIGITS})(?!\d)(?:\s*(?P<clock>గంట(?:ల(?:కు|కి|కే)?|కు|కి|కే)?)(?!లు|[\u0C3E-\u0C56]))?(?:\s*(?P<m>{_alt(_TE_M)}|[0-5]?\d)(?!{_LET}*ున్నర)(?:\s*(?P<mw>నిమిష(?:ాల(?:కు|కి|కే)?|ం)?))?)?)(?P<suf>కు|కి|కే|ికి|\s*(?:అవ్వగానే|అవగానే|కాగానే|అయ్యాక|అయ్యే|అయ్యేవరకు)|య్యే|య్యాక|వ్వగానే)?"),
    "kn": re.compile(rf"{_B}(?:(?P<part>{_PART['kn']})\s+)?(?:{_HM}(?P<ap>{_AMPM})?|(?P<half>{_alt(_KN_PARTS)})(?:\s*ಗಂಟೆ(?!ಗಳು)(?:ಗೆ)?)?|(?P<h>{_alt(_KN_H)}|{_DIGITS})(?!\d)(?:\s*(?P<clock>ಗಂಟೆ(?!ಗಳು)(?:ಗೆ)?))?(?:\s*(?P<m>{_alt(_KN_M)}|[0-5]?\d)(?:\s*(?P<mw>ನಿಮಿಷ(?:ಕ್ಕೆ)?))?)?)(?P<suf>ಕ್ಕೆ)?"),
    "hi": re.compile(rf"{_B}(?:(?P<part>{_PART['hi']})\s+)?(?:{_HM}(?P<ap>{_AMPM})?(?:\s*बजे)?|(?P<q>{nfc('साढ़े')}|साढे|सवा|पौने)\s+(?P<qh>{_alt(_HI_H)}|{_DIGITS}){_E}(?:\s*बजे)?|(?P<half>{nfc('डेढ़')}|डेढ|ढाई)(?:\s*बजे)?|(?P<h>{_alt(_HI_H)}|{_DIGITS}){_E}(?:\s*(?P<clock>बजकर\s+(?P<m>{_alt(_HI_M)}|[0-5]?\d)\s*मिनट|बजे))?)"),
    "en": re.compile(rf"{_B}(?:{_HM}(?P<ap>{_AMPM})?|(?P<noon>noon|midnight|midday)|(?P<rel>half past|half|quarter past|quarter to)\s+(?P<rh>{_alt(_EN_H)}|{_DIGITS})|(?P<h>{_alt(_EN_H)}|{_DIGITS})(?!\d)(?:\s+(?P<m>{_alt(_EN_M)}))?(?P<ap2>{_AMPM})?)(?![%\d]){_E}(?:\s*(?P<part>{_PART['en']}))?", re.IGNORECASE),
}
# an English number before an Indian clock word, as a recogniser may write what a caller says: "Monday eleven बजे", "eleven ಗಂಟೆಗೆ" ("one గంట పడుతుంది" is a length of time)
_READ_MIXED = re.compile(rf"{_B}(?:(?P<part>{_PART['te']}|{_PART['kn']}|{_PART['hi']})\s+)?(?:(?P<rel>half past|half|quarter past|quarter to)\s+(?P<rh>{_alt(_EN_H)})|(?!one\s+(?:గంట(?!ల?క)|ಗಂಟೆ(?!ಗೆ)))(?P<h>{_alt(_EN_H)})(?:\s+(?P<m>{_alt(_EN_M)}))?)\s*(?P<clock>గంట(?:ల(?:కు|కి|కే)?|కు|కి|కే)?(?!లు|[\u0C3E-\u0C56])|बजे|ಗಂಟೆ(?!ಗಳು)(?:ಗೆ)?)", re.IGNORECASE)
# such a number is only the end of another one, which is not read: "साढ़े five बजे" (half past five), "twenty five గంటలకి", "one two గంటలకి"
_MIXED_BEFORE = re.compile(rf"(?:{nfc('साढ़े')}|साढे|सवा|पौने|past|{_alt(_EN_H)}|{_alt(_EN_M)}|twenty|thirty|forty|fifty)[\s-]+$", re.IGNORECASE)
# "Monday 11 కి", "सोमवार 11 को", "ನಾಳೆ 11 ಕ್ಕೆ": a day, then an hour with "at" behind it. Only for the money check (without_times): 11 there is no amount
_DAY_AT = re.compile(nfc(
    rf"{_B}(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|సోమవారం|మంగళవారం|బుధవారం|గురువారం|శుక్రవారం|శనివారం|ఆదివారం|మండే|ట్యూస్‌?డే|ట్యూజ్‌?డే|వెడ్నెస్‌?డే|థర్స్‌?డే|ఫ్రైడే|సాటర్‌?డే|శాటర్‌?డే|సండే|రేపు|ఎల్లుండి|ఈరోజు"
    r"|सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार|मंडे|ट्यूसडे|वेडनेसडे|थर्सडे|फ्राइडे|सैटरडे|संडे|कल|परसों|आज|ಸೋಮವಾರ|ಮಂಗಳವಾರ|ಬುಧವಾರ|ಗುರುವಾರ|ಶುಕ್ರವಾರ|ಶನಿವಾರ|ಭಾನುವಾರ|ಮಂಡೇ|ಟ್ಯೂಸ್‌?ಡೇ|ವೆಡ್ನೆಸ್‌?ಡೇ|ಥರ್ಸ್‌?ಡೇ|ಫ್ರೈಡೇ|ಸ್ಯಾಟರ್‌?ಡೇ|ಸಂಡೇ|ನಾಳೆ|ನಾಡಿದ್ದು|ಇವತ್ತು)"
    rf"(?:\s+(?:morning|evening|afternoon|{_PART['te']}|{_PART['kn']}|{_PART['hi']}))?\s+(?P<at>(?:1[0-2]|[1-9]|{_alt(_EN_H)})\s*(?:కి|కు|కే|ಕ್ಕೆ|ಗೆ|को|ki|ku|ko)){_E}"), re.IGNORECASE)
_EN_FROM, _EN_TO, _EN_AT = re.compile(r"\b(?:from|between|since)\s+(?:(?:morning|evening|night)\s+)?$", re.IGNORECASE), re.compile(r"(?:\b(?:to|till|until|til|and|through)\s+(?:(?:morning|evening|night)\s+)?|[-–]\s*)$", re.IGNORECASE), re.compile(r"\b(?:at|by|around|after|before)\s+$", re.IGNORECASE)
_EN_FOR, _EN_A_DAY = re.compile(r"\bfor\s+$", re.IGNORECASE), re.compile(r"\s*(?:today|tonight|tomorrow|on\b|sharp)", re.IGNORECASE)   # "your visit for 9 tomorrow"
_TO_SAID = r"(?:టు|టూ|टु|टू|ಟು|ಟೂ)"   # "టెన్ టు నైన్", "दस टू नौ"
_THEN_TO_SAID, _TO_SAID_BEFORE = re.compile(rf"\s+{_TO_SAID}\s+(?=\S)"), re.compile(rf"(?P<n>\S+)\s+{_TO_SAID}\s+$")
_COMPACT = re.compile(r"(?:(?<=\bat\s)|(?<=\bby\s)|(?<=\bto\s)|(?<=\bfrom\s)|(?<=\btill\s)|(?<=\buntil\s)|(?<=\d[-–])|(?<=\d\s[-–]\s))(?P<h>[01]?\d|2[0-3])(?P<m>[0-5]\d)\b(?!\s*(?:rs|rupees|/)|[.,]\d)|\b(?P<h2>[01]?\d|2[0-3])(?P<m2>[0-5]\d)(?=\s*(?:to|till|until|[-–])\s*\d{3,4}\b)", re.IGNORECASE)
_CLOCK_WORD = re.compile(r"గంట(?!లు)|बजे|ಗಂಟೆ(?!ಗಳು)|o'?\s?clock", re.IGNORECASE)
_EN_THEN_TO = re.compile(rf"(?:{_AMPM}|\s*{_PART['en']})?\s*(?:(?:to|till|until)\b|[-–])\s*(?=\w)", re.IGNORECASE)
_EN_BARE_ENDS = re.compile(r"\s*(?:$|[^\w\s]|(?:and|or|to|till|until|on|in|every|from|today|tonight|tomorrow|sharp|during|daily|we|as|will|are|is|do|can|if|please)\b|[\u0900-\u0DFF])", re.IGNORECASE)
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
        return n(g["rh"], hours) * 60 + {"half past": 30, "half": 30, "quarter past": 15, "quarter to": -15}[g["rel"].casefold()]
    if g.get("q"):
        return n(g["qh"], hours) * 60 + {"सवा": 15, "पौने": -15}.get(g["q"], 30)
    if g.get("half"):
        if language == "te":
            return _TE_HALVES[g["half"]]
        return _KN_PARTS[g["half"]] if language == "kn" else 150 if g["half"] == "ढाई" else 90
    return n(g["h"], hours) * 60 + (n(g["m"], minutes) if g.get("m") else 0) if g.get("h") else None


_AM = re.compile(r"morning|మార్నింగ్|मॉर्निंग|ಮಾರ್ನಿಂಗ್|a\.?m\b|ఉదయ|పొద్దున|తెల్లవారు|सुबह|सवेरे|सबेरे|ಬೆಳ", re.IGNORECASE)
_NIGHT = re.compile(r"night|నైట్|नाइट|ನೈಟ್|రాత్రి|रात|ರಾತ್ರಿ", re.IGNORECASE)
_PM = re.compile(r"noon|ఈవెనింగ్|ఈవినింగ్|ఆఫ్టర్|ईवनिंग|इवनिंग|आफ्टर|ಈವ್ನಿಂಗ್|ಈವನಿಂಗ್|ಆಫ್ಟರ್|evening|p\.?m\b|మధ్యాహ్న|సాయ|दोपहर|शाम|ಮಧ್ಯಾಹ್ನ|ಸಂಜೆ|ಸಾಯಂ", re.IGNORECASE)


_EN_AFTER = re.compile(rf"{_AMPM}|\s*{_PART['en']}", re.IGNORECASE)


def _half(said: str, minute: int) -> str:
    if re.search(r"midnight", said, re.IGNORECASE):
        return "night"
    if minute >= 780:   # 13:00 and later on a 24-hour clock
        return "pm" if minute < 1440 else "night"
    return "am" if _AM.search(said) else "night" if _NIGHT.search(said) else "pm" if _PM.search(said) else ""


def _role(text: str, start: int, end: int, language: str) -> tuple[str, bool]:
    """What the words beside a time make of it, and whether they are there at all."""
    for side in (language, *(x for x in _FROM if x != language)):   # (digits are the same in every language: the word beside them says which it is)
        if side in _FROM:
            if _FROM[side].match(text, end):
                return "from", True
            if _TO[side].match(text, end):
                return "to", True
    before = text[:start]
    numbers = {**_TE_H, **_KN_H, **_HI_H}
    if (then := _THEN_TO_SAID.match(text, end)) and re.split(r"[\s.,!?।]", text[then.end():], maxsplit=1)[0] in numbers:
        return "from", True
    if (first := _TO_SAID_BEFORE.search(before)) and first["n"] in numbers:
        return "to", True
    if _EN_FROM.search(before):
        return "from", True
    if _EN_TO.search(before):
        return "to", True
    return ("from", True) if _EN_THEN_TO.match(text, end) else ("at", bool(_EN_AT.search(before)))


def read(text: str) -> list[Time]:
    """Every clock time in `text` (NFC it first: the positions are those of nfc(text)). A bare number is a time only beside a clock word, a part of the day, am/pm, or a from/until word; a length of time ("రెండు గంటలు", "two hours"), a
    number of days, an amount or a percentage is not one."""
    text = plain(text)
    out: list[Time] = []
    taken: list[tuple[int, int]] = []
    for language, reader in (("te", _READ["te"]), ("kn", _READ["kn"]), ("hi", _READ["hi"]), ("en", _READ_MIXED), ("en", _READ["en"])):
        for found in reader.finditer(text):
            start, end = found.span()
            if any(start < b and a < end for a, b in taken) or (reader is _READ_MIXED and _MIXED_BEFORE.search(text[:start])):
                continue
            minute = _value(found, language)
            if minute is None:
                continue
            g = found.groupdict()
            after = _EN_AFTER.match(text, end)   # figures are read by the first language: "10:30 PM", "9 in the evening"
            if after:
                end = after.end()
            role, marked = _role(text, start, end, language)
            marked = marked or bool(_EN_FOR.search(text[:start]) and _EN_A_DAY.match(text, end))
            clear = bool(after) or any(g.get(k) for k in ("part", "ap", "ap2", "clock", "mw", "dh", "noon", "rel", "q", "half", "suf"))
            if marked and not clear and text[end:end + 2].isascii() and not _EN_BARE_ENDS.match(text, end) and not any(rx.match(text, end) for rx in (*_FROM.values(), *_TO.values())):
                continue   # "up to 6 sarees", "at one place"
            if not (clear or marked) or _NOT_A_TIME.match(text, end):
                continue
            if g.get("dh") and "." in found.group(0) and not (g.get("part") or g.get("ap") or marked):
                continue   # 2.5 is a number
            taken.append((start, end))
            out.append(Time(start, end, minute % 720, role, _half(text[start:end], minute), bool(after) or any(g.get(k) for k in ("part", "ap", "ap2", "clock", "dh", "noon", "rel")) or bool(_CLOCK_WORD.search(found.group(0)) or _CLOCK_WORD.match(text[end:].lstrip()))))
    if _OPEN_OR_CLOSE.search(text) and not _MONEY.search(text):   # "opens at 1030 and closes at 2100"
        for m in _COMPACT.finditer(text):
            if not any(m.start() < b and a < m.end() for a, b in taken):
                minute = int(m["h"] or m["h2"]) * 60 + int(m["m"] or m["m2"])
                out.append(Time(m.start(), m.end(), minute % 720, _role(text, m.start(), m.end(), "en")[0], "pm" if minute >= 780 else "am" if (m["h"] or m["h2"]).startswith("0") else "", compact=True))
    out = [t for t in out if t.clear or t.role != "from" or not _counts_on(text, t, out)]
    return sorted(out, key=lambda t: t.start)


def _counts_on(text: str, t: Time, out: list[Time]) -> bool:
    """"9 to 10 colours", "తొమ్మిది నుంచి పది రంగులు": the second number belongs to a thing, so the first is no time either."""
    m = _SECOND.match(text, t.end)
    return m is not None and not _NO_THING.match(text, m.end()) and not any(x.start < m.end() and m.start("n") < x.end for x in out)


_SECOND = re.compile(rf"\s*(?:to|till|until|[-–]|నుంచి|నుండి|से|ಯಿಂದ|ರಿಂದ|ದಿಂದ|ನಿಂದ|ಿಂದ)\s*(?P<n>{_alt({**_EN_H, **_TE_H, **_KN_H, **_HI_H})}|{_DIGITS}){_E}(?=\s+{_LET})", re.IGNORECASE)
_NO_THING = re.compile(r"\s+(?:works?|is|are|would|suits?|only|fine|ok|okay|good|and|or|sir|madam|time|మంచి|టైమ్|టైం|మధ్య|లోపు|అండీ|మాత్రమే|ఉంట|अच्छा|ठीक|समय|टाइम|जी|के|तक|ಒಳ್ಳೆ|ಸಮಯ|ಟೈಮ್|ರೀ|ಇರ್ತ|ಇರುತ್ತ)|\s+(?:open|clos|తెరి|తెరు|మూస|ఓపెన్|క్లోజ్|खुल|खोल|बंद|ओपन|ತೆರೆ|ತೆಗೆ|ಮುಚ್ಚ|ಓಪನ್|రండి|రావ|వస్త|आइ|आना|आ\b|ಬನ್ನಿ|ಬರ)", re.IGNORECASE)   # "from 10 to 12 is a good time"
_MONEY = re.compile(r"₹|\brs\b|\binr\b|rupee|price|\bcost|thousand|hundred|lakh|\blacs?\b|crore|\d\s*k\b|రూపా|రూ\b|ధర|రేటు|వేల|వెయ్యి|వంద|లక్ష|కోట్ల|కోటి|रुप|रूप|रु\b|दाम|कीमत|हज|सौ|लाख|करोड़|ರೂಪಾ|ರೂ\b|ಬೆಲೆ|ಸಾವಿರ|ನೂರ|ಲಕ್ಷ|ಕೋಟಿ", re.IGNORECASE)


_OPEN_OR_CLOSE = re.compile(r"\bopen|\bclos|తెరి|తెరు|మూస|ఓపెన్|క్లోజ్|खुल|खोल|बंद|ओपन|ತೆರೆ|ತೆಗೆ|ಮುಚ್ಚ|ಓಪನ್|ಬಂದ್(?!ರ)", re.IGNORECASE)
_ASKS_A_TIME = re.compile(_OPEN_OR_CLOSE.pattern + r"|\bwhat time|\btimings?\b|\bwhen\b|గంటల|ఎప్పుడు|టైమ|बजे|कब|टाइम|ಗಂಟೆ|ಯಾವಾಗ|ಟೈಮ", re.IGNORECASE)


_HALF_WORD = re.compile(r"న్నర|डेढ|ढाई|साढ|ೂವರೆ|half past", re.IGNORECASE)
_PRICED = re.compile(r"\brates?\b|\bcharges?\b|రేట్|ఖరీదు|ప్రైస్|కాస్ట్|ఛార్జ్|रेट|प्राइस|कॉस्ट|चार्ज|भाव(?!न)|ರೇಟ್|ಪ್ರೈಸ್|ಕಾಸ್ಟ್|ಚಾರ್ಜ್|(?<![\u0c80-\u0cff])ದರ(?!್)", re.IGNORECASE)   # price words that _MONEY does not hold
_HOW_LATE = re.compile(r"(?:ఎంత|ಎಷ್ಟು)\s*(?:వరకు|వరకూ|టైమ|సేప|సమయ|ಗಂಟೆ|ಹೊತ್ತ|ಹೊತ್ತಿ|ಸಮಯ|ಟೈಮ)|\bhow much time\b")


def asks_a_time(text: str) -> bool:
    return bool(_ASKS_A_TIME.search(nfc(text)))


def without_how_late(text: str) -> str:
    """"ಎಷ್ಟು ಗಂಟೆಗೆ" (at how many hours) and "ఎంత వరకు" hold the word for "how much": no price is asked there."""
    return _HOW_LATE.sub(" ", nfc(text))


# "Half" hours that are surely a time (24 Dec 2026). The live rule before was: "పదిన్నర", "डेढ़", "ढाई" and "half" are blocked whatever they mean, "साढ़े दस" and "ಹತ್ತೂವರೆ" are spoken whatever they mean. Only what is SURE leaves that rule:
# tests/test_half_numbers_as_live.py holds every difference by name. Anything unclear stays in the text, and the money check decides as it did.
_COME = re.compile(nfc(rf"{_B}(?:రండి|రావచ్చు|రావాలి|వచ్చేయండి|వచ్చెయ్యండి|(?<!ले )(?<!लेके )(?:आइए|आइये|आइएगा|आइयेगा|आ जाइए|आ जाइये|आ जाना|आ सकत)|ಬನ್ನಿ|ಬರಬಹುದು|ಬರಬೇಕು)"))   # what the CALLER does; "వస్తుంది", "ಬರುತ್ತೆ", "आ जाएगी" is said of a price too
_STAY = re.compile(nfc(rf"{_B}(?:ఉంటాం|ఉంటాము|ఉన్నాం|(?:हम|यहाँ|यहां)(?=.*(?:रहेंगे|रहते हैं|हैं))|ಇರ್ತೀವಿ|ಇರುತ್ತೇವೆ|ಇದೀವಿ)"))
_OPENING = re.compile(nfc(_OPEN_OR_CLOSE.pattern + "|ತೆಗೀ|ತೆಗಿ"), re.IGNORECASE)
# giving, selling, starting, being had, costing: beside one of these a half may be the price ("పదిన్నరకి ఇస్తాం", "ढाई से शुरू है")
_GIVES = re.compile(nfc(r"ఇస్త|ఇచ్చ|ఇవ్వ|అమ్ముత|కొన(?:ండి|ుక్క)|తీసుక|దొరుక|ఉన్నాయి|మొదల|స్టార్ట్|ప్రారంభ|కావాల|వస్తుంద|వస్తాయ|పడుతుంద|అవుతుంద|दे द|दूं|देंगे|देते|देती|मिल|शुर[ूु]|स्टार्ट|ले ल|ले ज|लीजि|खरीद|ख़रीद|बेच|पड़|लगे|लगत|आ जाएग|आएग"
                        r"|ಕೊಡ|ಕೊಟ್ಟ|ಶುರು|ಸ್ಟಾರ್ಟ್|ಪ್ರಾರಂಭ|ಸಿಗ|ಇವೆ|ಬರುತ್ತ|ಬರತ್ತ|ತಗೊ|ತಗೋ|ಮಾರ(?:ಾ|ು)ತ್ತ|ಮಾರ್ತ|ಆಗುತ್ತ|ಕೊಂಡ"
                        r"|\b(?:gives?|sells?|starts?|starting|get|take|buy|costs?|comes)\b"), re.IGNORECASE)
_IS = re.compile(nfc(rf"{_B}(?:ఉంది|है|ಇದೆ){_E}"))   # ("ढाई का है आइए"; in "తెరిచి ఉంది", "खुला है" it belongs to the opening)
_HI_HALVES = rf"(?:(?:साढ़े|साढे)\s+(?:{_alt(_HI_H)})|डेढ़|डेढ|ढाई)"
_HALF_HOUR = nfc(rf"{_B}(?:{_alt({w: 1 for w in _TE_HALVES if 'న్నర' in w})}|{_alt({w: 1 for w in _KN_PARTS if w.endswith('ೂವರೆ')})}|{_HI_HALVES})")
_HOUR_ENDING = nfc(rf"(?:కి{_E}|కు{_E}|కల్లా|\s*(?:వరకు|వరకూ|దాకా|తర్వాత|తరువాత|లోపు|లోపల|ముందు|నుంచి|నుండి)|ಗೆ{_E}|ಕ್ಕೆ|\s*(?:ವರೆಗೆ|ವರೆಗೂ|ತನಕ|ಮೇಲೆ|ನಂತರ|ಆದ್ಮೇಲೆ|ಒಳಗೆ|ಮೊದಲು|ಯಿಂದ|ಇಂದ)|\s+(?:के बाद|के पहले|से पहले|तक|से{_E}))")
_PART_ANY = nfc("(?:" + "|".join(_PART[x] for x in ("te", "hi", "kn")) + ")")
_CLOCK_AFTER = nfc(r"\s*(?:గంట(?!లు)|ಗಂಟೆ(?!ಗಳು)|बजे)")
_ON_THE_CLOCK = re.compile(rf"(?:{_PART_ANY}\s+)?{_HALF_HOUR}{_CLOCK_AFTER}{_LET}*")
_WITH_ENDING = re.compile(rf"(?:{_PART_ANY}\s+)?{_HALF_HOUR}{_HOUR_ENDING}")
_WITH_PART = re.compile(rf"{_PART_ANY}\s+{_HALF_HOUR}{_E}(?!\s+में)")   # ("शाम को डेढ़ में": for that price)
_ANY_HALF = re.compile(rf"(?:{_PART_ANY}\s+)?{_HALF_HOUR}(?:{_HOUR_ENDING})?")
_ANY_HALF_NOT_FOR = re.compile(rf"(?:{_PART_ANY}\s+)?{_HALF_HOUR}(?:{_HOUR_ENDING}|{_E}(?!\s+में))")
_LIVE_BLOCKS = re.compile(nfc("న్నర|डे[ढ]|ढाई"))   # the halves the live rule never lets through
_ANY_HOUR = rf"(?:{_HALF_HOUR}|{_alt(_TE_H)}|{_alt(_KN_H)}|{_alt(_HI_H)}|{_HM.replace('?P<dh>', '?:').replace('?P<dm>', '?:')}|{_DIGITS})(?:{_CLOCK_AFTER}{_LET}*?)?"
_FROM_ANY, _TILL_ANY = nfc(r"\s*(?:నుంచి|నుండి|నించి|से|ಯಿಂದ|ರಿಂದ|ಇಂದ|ಿಂದ)"), nfc(r"\s*(?:వరకు|వరకూ|దాకా|तक|[ರಯದ]?ವರೆಗೆ|[ರಯದ]?ವರೆಗೂ|ತನಕ)")
_DAY_LONG = re.compile(rf"{_B}{_PART_ANY}\s+{_ANY_HOUR}{_FROM_ANY}\s*(?:{_PART_ANY}\s+)?{_ANY_HOUR}{_TILL_ANY}{_LET}*")   # "from ... in the morning until ... at night": no price is said so
_DAY_LONG_BEGINS = re.compile(rf"{_B}{_PART_ANY}\s+{_ANY_HOUR}{_FROM_ANY}{_LET}*")
_ON_THE_WAY = re.compile(nfc(r"\s*(?:(?:మా|మీరు|మన|షాపుకి|షాపుకు|షాప్\u200c?కి|దుకాణానికి|ఇక్కడికి|తప్పకుండా|మళ్ళీ|మళ్లీ|ఒకసారి|నేరుగా|ఇక్కడే|आप|हमारी|दुकान|पर|ज़रूर|जरूर|यहाँ|यहां|कल|फिर)\s*)*"))


def gives(text: str) -> bool:
    """Is something given, sold, started or to be had in this sentence?"""
    return bool(_GIVES.search(nfc(text)))


def without_half_hours(text: str, *, item_named: bool = False, time_asked: bool = False, price_before: bool = False) -> str:
    """The text without the "half" hours that are surely times. `item_named`: the name of an item is in it, so a part of the day alone is not enough; `time_asked`: the caller asked about a time and not about a price;
    `price_before`: but about a price one turn earlier, so the answer may hold both."""
    plain = nfc(text)
    if _MONEY.search(plain) or _PRICED.search(plain):
        return text
    plain = _ON_THE_CLOCK.sub(" ", _DAY_LONG.sub(" ", plain))
    out: list[str] = []
    for clause in re.split(r"(?<=[,;:!?।…])|(?<=\.)(?=\s|$)", plain):   # what makes it a time stands in its own clause
        if time_asked and not item_named and not _GIVES.search(clause) and (_OPENING.search(clause) or not _IS.search(clause)):   # ("ढाई से शुरू है", "डेढ़ का है" may be a price even then)
            clause = _ANY_HALF_NOT_FOR.sub(lambda m: m.group(0) if price_before and _LIVE_BLOCKS.search(m.group(0)) and not re.match(_PART_ANY, m.group(0)) else " ", clause)
        if not _GIVES.search(clause) and (_OPENING.search(clause) or (came := _COME.search(clause)) and not _IS.search(clause) or _STAY.search(clause)):
            opening, came = _OPENING.search(clause) or _STAY.search(clause), _COME.search(clause)
            for rx in (_WITH_ENDING,) if item_named else (_WITH_ENDING, _WITH_PART):
                for m in reversed(list(rx.finditer(clause))):
                    if opening is not None and _LIVE_BLOCKS.search(m.group(0)) and not (_OPENING.search(clause, m.end()) or _STAY.search(clause, m.end()) or came is not None and came.start() >= m.end()):
                        continue   # "తెరిచి చూస్తే పదిన్నరకి ఉంది": the word that makes it a time comes after the time
                    if opening is None and came is not None and _LIVE_BLOCKS.search(m.group(0)) and not _ON_THE_WAY.fullmatch(_ANY_HALF.sub(" ", clause[m.end():max(m.end(), came.start())])):
                        continue   # "ఒకటిన్నరకి ... రండి": a word between them that we do not know
                    clause = clause[:m.start()] + " " + clause[m.end():]
                    came = _COME.search(clause)
        out.append(clause)
    return "".join(out)


def without_times(text: str, *, price_asked: bool = False, time_asked: bool = False) -> str:
    """The text for the MONEY check, its clock times taken out: "పదిన్నర" (half past ten) and "half past ten" read like half a lakh there, so a right answer about the hours was replaced by "I will ask the owner" (24 Dec 2026).
    An amount is never hidden from that check: the text stays as it is when it holds any word of money or price, or when the caller asked for a price and not for a time ("how much?" "పదిన్నర": ten and a half thousand). Otherwise a time goes
    only when it is said as one: with a part of the day or a clock word, or (no price asked) from / until in a sentence about opening or closing."""
    plain = nfc(text)
    if _MONEY.search(plain) or _PRICED.search(plain) or (price_asked and not time_asked):
        return text
    plain = _DAY_AT.sub(lambda m: m.group()[: m.start("at") - m.start()] + " ", plain)
    about_hours = not price_asked and bool(_OPEN_OR_CLOSE.search(plain))
    for t in reversed(read(plain)):
        if t.compact:
            continue   # "at 1500" may be a price
        if _HALF_WORD.search(plain[t.start:t.end]) and "half past" not in plain[t.start:t.end].casefold() or re.match(r"\s+and\s+(?:a\s+)?half\b", plain[t.end:], re.IGNORECASE):
            continue   # the halves are judged in without_half_hours; "until ten and a half" is no "until ten"
        if t.clear or (about_hours and t.role != "at"):
            plain = plain[: t.start] + " " + plain[t.end:]
    return plain


def day_long_at(buf: str, cut: int) -> tuple[int, int | None] | None:
    """Does a cut at `cut` tear "from ... in the morning until ... at night", or part it from the word that follows it ("తెరిచి ఉంటాం")? (where it begins, where the word after it ends); None as the end: that is not here yet."""
    if nfc(buf) != buf or (m := next((m for m in reversed(list(_DAY_LONG_BEGINS.finditer(buf))) if m.start() < cut), None)) is None:   # (the last one before the cut: a day with a lunch break has two)
        return None
    whole = _DAY_LONG.match(buf, m.start())
    if whole is None:   # still being written, or something else follows "from"
        rest = buf[m.end():]
        return (m.start(), None) if len(rest) < 40 and not re.search(r"[.!?।,]", rest) else None
    after = re.match(r"\s*\S+(?=\s)", buf[whole.end():]) if buf[whole.end():whole.end() + 1].isspace() else None
    if after is None:
        return (m.start(), None) if whole.end() >= cut - 1 else None
    end = whole.end() + after.end() + 1
    return (m.start(), end) if cut < end else None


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


# ------------------------------------------------------------------------------------------------ dates
_MONTH_WORDS = (
    ("january", "jan", "జనవరి", "जनवरी", "ಜನವರಿ"), ("february", "feb", "ఫిబ్రవరి", "फ़रवरी", "फरवरी", "ಫೆಬ್ರವರಿ"), ("march", "మార్చి", "मार्च", "ಮಾರ್ಚ್"), ("april", "ఏప్రిల్", "अप्रैल", "ಏಪ್ರಿಲ್"), ("may", "మే", "मई", "ಮೇ"),
    ("june", "జూన్", "जून", "ಜೂನ್"), ("july", "జూలై", "जुलाई", "ಜುಲೈ"), ("august", "aug", "ఆగస్టు", "ఆగస్ట్", "अगस्त", "ಆಗಸ್ಟ್"), ("september", "sept", "sep", "సెప్టెంబర్", "सितंबर", "सितम्बर", "ಸೆಪ್ಟೆಂಬರ್"),
    ("october", "oct", "అక్టోబర్", "अक्टूबर", "ಅಕ್ಟೋಬರ್"), ("november", "nov", "నవంబర్", "नवंबर", "नवम्बर", "ನವೆಂಬರ್"), ("december", "dec", "డిసెంబర్", "दिसंबर", "दिसम्बर", "ಡಿಸೆಂಬರ್"),
)
_MONTH = {nfc(w): i + 1 for i, words in enumerate(_MONTH_WORDS) for w in words}
_DAY_NUMBER = {str(n): n for n in range(1, 32)} | {number(n, language): n for language in LANGUAGES for n in range(1, 32)} | {number(n, "en").replace(" ", "-"): n for n in range(21, 32)}
_NTH = r"(?:st|nd|rd|th|వ|వ|वीं|ನೇ|ನೆಯ)?"
_OF_A_MONTH = r"(?:తేదీ|తారీఖు|तारीख|ತಾರೀಖು|ತಾರೀಕು|ತಾರೀಖ|ದಿನಾಂಕ|డేట్|डेट|ಡೇಟ್)"
_NO_DATE_AFTER = r"(?!\s*(?:cross|floor|main|street|block|phase|road|lane|sector|class|standard|anniversary|birthday|month|time|year|one|piece|person|to\b|-))"   # "the 9th cross"
_EN_NTH = {w: i + 1 for i, w in enumerate(("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth", "twentieth"))} | {"thirtieth": 30}
_EN_NTH |= {f"{ten}{gap}{w}": base + n for ten, base in (("twenty", 20), ("thirty", 30)) for gap in (" ", "-") for w, n in list(_EN_NTH.items())[:9] if base + n < 32}
_TE_NTH = {f"{w[:-1]}ో": n for n in range(2, 32) if (w := number(n, "te"))[-1] in "ుి"} | {f"{number(n, 'te')}వ": n for n in range(2, 32)} | {"ఒకటో": 1, "ఇరవయ్యో": 20, "ముప్పయ్యో": 30, "ముప్పైయో": 30, "ఇరవైయో": 20}
_KN_NTH = {f"{w[:-1]}ನೇ": n for n in range(1, 32) if (w := number(n, "kn"))} | {f"{w[:-1]}ನೆಯ": n for n in range(1, 32) if (w := number(n, "kn"))}
_TE_ON = {f"{number(n, 'te')}న": n for n in range(1, 32)}   # ఇరవై ఐదున: "on the 25th"
_HI_DAY = {w: n for w, n in {number(n, "hi"): n for n in range(3, 32)}.items()}   # ("एक को", "दो को": to one, to two)
_LATE_DAY = {number(n, language): n for language in ("te", "kn") for n in range(13, 32)}
# a day of the month without its month: "on the 25th", "25న", "ఐదో తారీఖు", "ಇಪ್ಪತ್ತೈದನೇ ತಾರೀಖು", "पच्चीस को"; "25కి" only above twelve (it may be an hour)
_DAY_ONLY = re.compile(rf"{_B}(?:(?P<a>0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th){_E}{_NO_DATE_AFTER}|the\s+(?P<b>{_alt(_EN_NTH)}){_E}{_NO_DATE_AFTER}(?=\s*(?:$|[^\w\s]|(?:of|is|are|also|too|and|we|you|will|it|at|from|in|morning|evening)\b))"
                       rf"|(?P<c>{_alt(_TE_NTH)}|{_alt(_KN_NTH)})\s*{_OF_A_MONTH}{_LET}*|(?P<d>[1-9]|[12]\d|3[01])\s*(?:వ|ో|ನೇ|ನೆಯ)\s*{_OF_A_MONTH}{_LET}*|(?P<e>{_alt(_TE_ON)}){_E}|(?P<f>[1-9]|[12]\d|3[01])న{_E}"
                       rf"|(?P<g>{_alt(_HI_DAY)}|[1-9]|[12]\d|3[01])\s+को{_E}|(?P<i>1[3-9]|2\d|3[01]|{_alt(_LATE_DAY)})\s*(?:కి|కు|ಕ್ಕೆ){_E}|(?<=\bon )(?P<j>1[3-9]|2\d|3[01])(?=\s*(?:$|[?!.,]|is\b|also\b|we\b|you\b)))", re.IGNORECASE)
_DAYS_ONLY = {**{w: n for w, n in _EN_NTH.items()}, **_TE_NTH, **_KN_NTH, **_TE_ON, **_HI_DAY, **_LATE_DAY}
# the holidays that have the same date every year; every other festival moves, and its date is not known here
_FIXED = tuple((month, day, re.compile(rf"{_B}(?<!telugu )(?<!hindu )(?<!before )(?<!after )(?<!తెలుగు )(?:{nfc(words)})(?!{_LET}*\s*(?:eve|week|season|sale|offer|collection|shopping|discount|ఈవ్|ముందు|తర్వాత|ఆఫర్|కలెక్షన్|सेल|ऑफर|के बाद|से पहले|ಮೊದಲು|ಮುಂಚೆ|ನಂತರ|ಆಫರ್))(?:\s+(?:day|డే|डे|ಡೇ)(?!{_LET}))?{_LET}*", re.IGNORECASE)) for month, day, words in (
    (12, 25, r"christmas|x-?mas|క్రిస్\u200c?మస్|క్రిస్టమస్|క్రిష్మస్|क्रिसमस|क्रिस्मस|ಕ್ರಿಸ್\u200c?ಮಸ್"), (1, 1, r"new year(?:['’]?s)?|న్యూ\s?ఇయర్|కొత్త సంవత్సరం|नया साल|नए साल|नये साल|न्यू\s?ईयर|न्यू\s?इयर|ನ್ಯೂ\s?ಇಯರ್|ಹೊಸ\s?ವರ್ಷ"),
    (1, 26, r"republic day|రిపబ్లిక్ డే|గణతంత్ర దినోత్సవం|गणतंत्र दिवस|रिपब्लिक डे|ಗಣರಾಜ್ಯೋತ್ಸವ|ರಿಪಬ್ಲಿಕ್ ಡೇ"), (8, 15, r"independence day|ఇండిపెండెన్స్ డే|స్వాతంత్ర్య దినోత్సవం|స్వాతంత్ర దినోత్సవం|स्वतंत्रता दिवस|इंडिपेंडेंस डे|ಸ್ವಾತಂತ್ರ್ಯ ದಿನ|ಇಂಡಿಪೆಂಡೆನ್ಸ್ ಡೇ"),
    (10, 2, r"gandhi jayanti|గాంధీ జయంతి|गांधी जयंती|गाँधी जयंती|ಗಾಂಧಿ ಜಯಂತಿ")))
_DATE = re.compile(rf"{_B}(?:(?P<d1>{_alt(_DAY_NUMBER)}){_NTH}\s+(?:of\s+|తేదీ\s+|तारीख\s+)?(?P<m1>{_alt(_MONTH)})|(?P<m2>{_alt(_MONTH)})\s+(?P<d2>{_alt(_DAY_NUMBER)}){_NTH}|(?P<d3>{_alt(_DAY_NUMBER)}){_NTH}\s*(?:తేదీ|తారీఖు|तारीख|ತಾರೀಖು|ತಾರೀಕು|ತಾರೀಖ)){_LET}*", re.IGNORECASE)


def _next(today: date, day: int, month: int | None) -> date | None:
    for ahead in range(13):
        y, mth = divmod(today.month - 1 + ahead, 12)
        if month not in (None, mth + 1):
            continue
        try:
            found = date(today.year + y, mth + 1, day)
        except ValueError:
            continue
        if found >= today:
            return found
    return None


_AN_HOUR_BEFORE = re.compile(rf"{_B}(?:0?[1-9]|1[0-2]|{_alt(_TE_H)}|{_alt(_KN_H)}|{_alt(_HI_H)})(?:\s*(?:గంటల|ಗಂಟೆ|बजे))?[\s:.\-]*$")


def dates(text: str, today: date) -> list[tuple[int, int, date]]:
    """Every calendar date a sentence names ("25 December", "డిసెంబర్ ఇరవై ఐదు", "25 तारीख", "on the 25th", "Christmas"), as the next one of it from today; positions are those of nfc(text)."""
    said = plain(text)
    found = [(m.start(), m.end(), _DAY_NUMBER[(m["d1"] or m["d2"] or m["d3"]).casefold()], _MONTH.get((m["m1"] or m["m2"] or "").casefold())) for m in _DATE.finditer(said)]
    found += [(m.start(), m.end(), day, month) for month, day, rx in _FIXED for m in rx.finditer(said)]
    for m in _DAY_ONLY.finditer(said):
        if (m["i"] or m["g"]) and _AN_HOUR_BEFORE.search(said[:m.start()]):
            continue   # "6:30 కి", "6-30 కి", "ఆరు ముప్పైకి", "शाम 6:30 को": half past six
        word = next(v for v in m.groupdict().values() if v).casefold()
        found.append((m.start(), m.end(), int(word) if word.isdecimal() else _DAYS_ONLY[word], None))
    out: list[tuple[int, int, date]] = []
    for a, b, day, month in sorted(found, key=lambda f: (f[3] is None, f[0])):   # (one with its month first: "25th December" is not also "the 25th")
        if not any(a < y and x < b for x, y, _ in out) and (when := _next(today, day, month)) is not None:
            out.append((a, b, when))
    return sorted(out)
