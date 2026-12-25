"""A date in the owner's words that is over (25 Dec 2026: "20% off until 15 November 2026" was offered on a call in January). The model does not compare dates reliably, so the code does, and says it right behind the sentence.
Only an END is over ("until", "last date", "వరకు", the second date of a range), whatever it is about: a beginning that is past ("free delivery from 1 December 2026") is true today (26 Dec 2026). A date without a year is left alone: nobody can
say which year is meant. Pure functions."""

# ruff: noqa: E501
from __future__ import annotations

import calendar
import re
from datetime import date

_MONTHS = (
    "january jan జనవరి जनवरी ಜನವರಿ", "february feb ఫిబ్రవరి फरवरी फ़रवरी ಫೆಬ್ರವರಿ", "march mar మార్చి मार्च ಮಾರ್ಚ್", "april apr ఏప్రిల్ अप्रैल ಏಪ್ರಿಲ್", "may మే मई ಮೇ", "june jun జూన్ जून ಜೂನ್",
    "july jul జూలై జులై जुलाई ಜುಲೈ", "august aug ఆగస్టు ఆగస్ట్ अगस्त ಆಗಸ್ಟ್", "september sept sep సెప్టెంబర్ सितंबर सितम्बर ಸೆಪ್ಟೆಂಬರ್", "october oct అక్టోబర్ अक्टूबर अक्तूबर ಅಕ್ಟೋಬರ್", "november nov నవంబర్ नवंबर नवम्बर ನವೆಂಬರ್",
    "december dec డిసెంబర్ दिसंबर दिसम्बर ಡಿಸೆಂಬರ್",
)
_MONTH_OF = {word: i for i, words in enumerate(_MONTHS, start=1) for word in words.split()}
_MONTH = "(" + "|".join(sorted(map(re.escape, _MONTH_OF), key=len, reverse=True)) + ")"
_YEAR = r"(20\d\d)(?!\d)"
_DAY = r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?"
_DATES = re.compile(
    rf"(?:(?<!\d){_YEAR}\s*(?:ರ|లో|के|की)?\s*{_MONTH}\s*(\d{{1,2}})(?![\d:]))"   # "2026 నవంబర్ 15", "2026ರ ನವೆಂಬರ್ 15"
    rf"|(?:{_DAY}\s*(?:of\s+)?[-\s]?{_MONTH}\.?[-,\s]*{_YEAR})"
    rf"|(?:(?<![^\W\d_]){_MONTH}\.?\s+{_DAY},?\s+{_YEAR})"
    r"|(?:(?<![\d/.-])(\d{1,2})[/.-](\d{1,2})[/.-]((?:20)?\d\d)(?![\d/.-]?\d))"
    r"|(?:(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d))"
    rf"|(?:(?<![^\W\d_]){_MONTH}\.?,?\s+{_YEAR})", re.IGNORECASE)
_SENTENCE = re.compile(r"[^\n]+?(?:[!?।;](?=\s|$)|(?<!\bRs)\.(?=\s|$)|\n|$)")


def _date(m: re.Match[str]) -> date | None:
    y0, m0, d0, d1, m1, y1, m2, d2, y2, d3, m3, y3, y4, m4, d4, m5, y5 = m.groups()
    try:
        if m0:
            return date(int(y0), _MONTH_OF[m0.casefold()], int(d0))
        if m1:
            return date(int(y1), _MONTH_OF[m1.casefold()], int(d1))
        if m2:
            return date(int(y2), _MONTH_OF[m2.casefold()], int(d2))
        if d3:
            return date(int(y3) + (2000 if len(y3) == 2 else 0), int(m3), int(d3))   # India writes the day first
        if y4:
            return date(int(y4), int(m4), int(d4))
        month = _MONTH_OF[m5.casefold()]
        return date(int(y5), month, calendar.monthrange(int(y5), month)[1])   # "until November 2026": its last day
    except ValueError:
        return None


# what stands in front of a date that is an end, and behind it
_END_BEFORE = re.compile(
    r"(?:\b(?:until|till|til|up\s*to|through|by|before|valid\s+to|end(?:s|ed|ing)?(?:\s+on)?|expir(?:es|ed|y)(?:\s+on)?|clos(?:es|ed|ing)(?:\s+on)?|deadline)\s*(?:the\s+)?(?:end\s+of\s+)?[:\s]*"
    r"|(?:\b(?:last|closing|end|expiry)\s+(?:date|day)\b|ఆఖరి\s*తేదీ|చివరి\s*తేదీ|अंतिम\s*(?:तिथि|तारीख)|आखिरी\s*(?:तिथि|तारीख)|ಕೊನೆಯ?\s*(?:ದಿನಾಂಕ|ದಿನ|ತಾರೀಕು))[^.\d]{0,40}"
    rf"|(?:\d|{_MONTH})\S{{0,2}}\s*(?:to|-|–|—|నుండి|నుంచి|से|ರಿಂದ)\s*)$", re.IGNORECASE)   # (the last line: the second date of a range)
_END_BEHIND = re.compile(
    r"^\s*(?:(?:వ\s*)?(?:తేదీ|తారీఖు)?\s*(?:వరకు|వరకూ|దాకా|లోపు|లోగా|లోపల)|(?:तारीख)?\s*(?:तक|से\s*पहले|के\s*पहले)(?![\u0900-\u0963])|(?:ರ|ನೇ|ಕ್ಕೆ)?\s*(?:ತಾರೀಕಿನ|ದಿನಾಂಕದ)?\s*(?:ವರೆಗ|ವರೆಗೂ|ತನಕ|ಒಳಗೆ)|is\s+the\s+(?:last|closing)\b)", re.IGNORECASE)
_LONGER = re.compile(r"\bextend|పొడిగ|बढ़ा|ವಿಸ್ತರಿ", re.IGNORECASE)
REMARK = " (CHECKED: this is over)"


def over(sentence: str, today: date) -> date | None:
    """The end this sentence names, when it is before today; None when it names none, or any date in it is not past."""
    found = [(m, _date(m)) for m in _DATES.finditer(sentence)]
    if any(d is None or d >= today for _, d in found):
        return None
    ends = [(m, d) for m, d in found if d is not None and (_END_BEFORE.search(sentence[: m.start()]) or _END_BEHIND.search(sentence[m.end() :]))]
    return max(d for _, d in ends) if ends and not _LONGER.search(sentence[ends[-1][0].end() :]) else None


def marked(text: str, today: date) -> str:
    """The owner's text with a short remark in each sentence whose end is over: in front of its full stop, so that whoever takes sentences out later (a call without prices) never parts the two."""
    def remark(m: re.Match[str]) -> str:
        if over(m[0], today) is None:
            return m[0]
        said = m[0].rstrip().rstrip(".!?।;")
        return f"{said}{REMARK}{m[0][len(said) :]}"

    return _SENTENCE.sub(remark, text)
