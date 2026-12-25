"""A date in the owner's words that is over (25 Dec 2026: "20% off until 15 November 2026" was offered on a call in January). The model does not compare dates reliably, so the code does, and says it right behind the sentence.
Every sentence whose dates (day, month and YEAR written) all lie before today is marked, whatever it is about: no list of words for offers. A date without a year is left alone: nobody can say which year is meant. Pure functions."""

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
    rf"(?:{_DAY}\s*(?:of\s+)?[-\s]?{_MONTH}\.?[-,\s]*{_YEAR})"
    rf"|(?:(?<![^\W\d_]){_MONTH}\.?\s+{_DAY},?\s+{_YEAR})"
    r"|(?:(?<![\d/.-])(\d{1,2})[/.-](\d{1,2})[/.-]((?:20)?\d\d)(?![\d/.-]?\d))"
    r"|(?:(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d))"
    rf"|(?:(?<![^\W\d_]){_MONTH}\.?,?\s+{_YEAR})", re.IGNORECASE)
_SENTENCE = re.compile(r"[^\n]+?(?:[!?।;](?=\s|$)|(?<!\bRs)\.(?=\s|$)|\n|$)")


def _date(m: re.Match[str]) -> date | None:
    d1, m1, y1, m2, d2, y2, d3, m3, y3, y4, m4, d4, m5, y5 = m.groups()
    try:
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


def over(sentence: str, today: date) -> date | None:
    """The last date of this sentence when all of its dates are before today; None when it has none, or one that is not over."""
    dates = [_date(m) for m in _DATES.finditer(sentence)]
    known = [d for d in dates if d is not None]
    return max(known) if known and len(known) == len(dates) and max(known) < today else None


def marked(text: str, today: date) -> str:
    """The owner's text with a remark behind each sentence whose dates are over."""
    def remark(m: re.Match[str]) -> str:
        sentence = m[0]
        if (last := over(sentence, today)) is None:
            return sentence
        return f"{sentence.rstrip()} (CHECKED: {last.day} {last.strftime('%B %Y')} is over. An offer, event or course that ended then is over too: if asked, say it is over, without its discount; never offer it.)"

    return _SENTENCE.sub(remark, text)
