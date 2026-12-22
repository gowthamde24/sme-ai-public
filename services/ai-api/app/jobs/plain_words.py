"""The plain ways of asking for each of the six team members, in English, Telugu, Hindi and Kannada, and the times in a sentence. Pure functions; nothing is stored or logged.

The model reads the sentence first (app/jobs/describe.py). These words are the safety net under it: the owner wrote "When a new enquiry comes from my website, call them back the same day, between 10 am and 6 pm" and was told
"I could not tell who you mean" (21 Dec 2026). They answer only when exactly one team member is meant; a named person or a one-off list is none of the six."""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import re

_F = re.IGNORECASE
_NEW_LEAD = r"(?:enquir\w*|inquir\w*|\bleads?\b|ఎంక్వైరీ|ఎంక్వయిరీ|విచారణ|లీడ్|पूछताछ|इन्क्वायरी|इंक्वायरी|एन्क्वायरी|लीड|ವಿಚಾರಣೆ|ಎಂಕ್ವೈರಿ|ಲೀಡ್)"
_CALL = r"(?:\bcall(?:s|ed|ing)?\b|\bphone (?:them|him|her|every)|\bring (?:them|him|her|every)|కాల్|ఫోన్|कॉल|फ़ोन|फोन|ಕಾಲ್|ಫೋನ್|ಕರೆ)"
_WHENEVER = r"(?:\bnew\b|\bevery\b|\beach\b|\bwhen(?:ever)?\b|\bany\b|\bas soon as\b|కొత్త|ప్రతి|వచ్చిన|వస్తే|రాగానే|नई|नए|नया|हर|जब|आते ही|आए तो|ಹೊಸ|ಪ್ರತಿ|ಬಂದಾಗ|ಬಂದ ತಕ್ಷಣ|ಬಂದರೆ)"
_ANSWER = (r"\b(?:answer|pick up|attend|receive|take)\b.{0,30}\b(?:calls?|phones?|callers?)\b|\bwhen (?:customers?|people|someone|somebody|anyone) calls?\b|"
           r"(?:కాల్స్?|ఫోన్)(?: ?కి)?.{0,14}(?:ఎత్త|ఆన్సర్|అటెండ్|లిఫ్ట్)|(?:कॉल|फ़ोन|फोन)(?:्स)?.{0,14}(?:उठा|का जवाब|रिसीव|अटेंड)|(?:ಕಾಲ್|ಫೋನ್|ಕರೆ)(?:ಗಳು|ಗಳನ್ನು|ಗೆ|ಗಳಿಗೆ)?.{0,14}(?:ಎತ್ತ|ಉತ್ತರಿಸ|ಅಟೆಂಡ್|ರಿಸೀವ್)")
_FOLLOW = r"\bfollow[- ]?ups?\b|\bfollow (?:them|customers|people)\b|ఫాలో ?అప్|ఫాలోఅప్|फ़ॉलो ?-?अप|फॉलो ?-?अप|ಫಾಲೋ ?-?ಅಪ್|ಫಾಲೋಅಪ್"
_VISIT = r"\b(?:visits?|appointments?|demo class(?:es)?|test drives?)\b|విజిట్|అపాయింట్‌?మెంట్|विज़िट|विजिट|अपॉइंटमेंट|ವಿಸಿಟ್|ಭೇಟಿ|ಅಪಾಯಿಂಟ್‌?ಮೆಂಟ್"
_VISIT_DO = r"\b(?:remind|reminders?|book|booking|fix|schedule)\b|గుర్తు|రిమైండ్|బుక్|याद|रिमाइंड|बुक|ನೆನಪ|ರಿಮೈಂಡ್|ಬುಕ್"
_OFFER = r"\b(?:offers?|festival (?:wish|greet|message)\w*|new (?:arrivals?|collection|stock))\b|ఆఫర్|పండగ|పండుగ|కొత్త కలెక్షన్|ऑफ़र|ऑफर|त्योहार|नया कलेक्शन|ಆಫರ್|ಹಬ್ಬ|ಹೊಸ ಕಲೆಕ್ಷನ್"
_SEND = r"\b(?:send|tell|message|share|announce|whatsapp)\b|పంప|చెప్ప|మెసేజ్|भेज|बता|मैसेज|ಕಳಿಸ|ಕಳುಹಿಸ|ಹೇಳಿ|ತಿಳಿಸ|ಮೆಸೇಜ್"
_FIND = r"\b(?:find|search|look for|get me)\b.{0,30}\b(?:new )?(?:customers?|buyers?|shops?|businesses|dealers?|clients?|leads?)\b|కొత్త (?:కస్టమర్|కొనుగోలుదారు|షాపు)\S*.{0,20}(?:వెతుకు|వెతక|కనుక్కో|చూడు)|नए (?:ग्राहक|कस्टमर|खरीदार|दुकान)\S*.{0,16}(?:ढूँढ|ढूंढ|खोज)|ಹೊಸ (?:ಗ್ರಾಹಕ|ಕಸ್ಟಮರ್|ಅಂಗಡಿ)\S*.{0,16}(?:ಹುಡುಕ|ಹುಡುಕಿ)"
# a one-off list ("call everyone who enquired last month"): that is Call people, none of the six
_ONE_OFF = re.compile(r"\b(?:everyone|everybody|all the|all (?:leads|customers|enquir\w+)|last (?:week|month)|this (?:week|month)|yesterday|old (?:leads|customers))\b|అందరికీ|అందరికి|పోయిన నెల|గత నెల|ఈ నెల|सबको|सभी|पिछले|इस महीने|ಎಲ್ಲರಿಗೂ|ಎಲ್ಲರಿಗು|ಕಳೆದ ತಿಂಗಳ|ಈ ತಿಂಗಳ", _F)


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, _F) is not None


def kind_of(text: str) -> str | None:
    """The one team member the sentence plainly asks for, or None."""
    t = " ".join(text.split())
    found: list[str] = []
    if _has(_FIND, t):
        found.append("researcher")
    if _has(_ANSWER, t) and not _has(_NEW_LEAD, t):
        found.append("answer_calls")
    if _has(_FOLLOW, t):
        found.append("followups")
    if _has(_VISIT, t) and _has(_VISIT_DO, t):
        found.append("store_visits")
    if _has(_OFFER, t) and _has(_SEND, t):
        found.append("offers")
    if _has(_NEW_LEAD, t) and _has(_CALL, t) and _has(_WHENEVER, t) and not _ONE_OFF.search(t) and "researcher" not in found and "followups" not in found:
        found.append("speed_to_lead")
    return found[0] if len(found) == 1 else None


# ------------------------------------------------------------------------------------------------------------------ the times
_DIGITS = str.maketrans("౦౧౨౩౪౫౬౭౮౯०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯", "0123456789" * 3)
_AM = r"a\.?m\.?|ఉదయం|పొద్దున్నే?|सुबह|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ"
_PM = r"p\.?m\.?|సాయంత్రం|మధ్యాహ్నం|రాత్రి|शाम|दोपहर|रात|ಸಂಜೆ|ಮಧ್ಯಾಹ್ನ|ರಾತ್ರಿ"
_TIME = rf"(?:(?P<b{{0}}>{_AM}|{_PM})\s*)?(?P<h{{0}}>\d{{{{1,2}}}})(?:[:.](?P<m{{0}}>[0-5]\d))?\s*(?:గంటల?|बजे|ಗಂಟೆ\S*|o'?clock)?\s*(?P<a{{0}}>{_AM}|{_PM})?"
_JOIN = r"\s*(?:-|–|to|till|until|and|నుంచి|నుండి|से|ರಿಂದ|ಇಂದ)\s*"
_RANGE = re.compile(_TIME.format(1) + _JOIN + _TIME.format(2), _F)
_NOW = re.compile(r"\b(?:right away|immediately|at once|instantly|straight away|same day)\b|వెంటనే|వెంటనె|రాగానే|అదే రోజు|तुरंत|तुरन्त|फ़ौरन|फौरन|आते ही|उसी दिन|ತಕ್ಷಣ|ಕೂಡಲೇ|ಅದೇ ದಿನ", _F)
_AFTER = re.compile(r"(?:after|within|in)\s+(\d{1,3})\s*min|(\d{1,3})\s*(?:నిమిషా\S*|मिनट|मिनिट|ನಿಮಿಷ\S*)", _F)
# "within an hour", "in 2 hours", "half an hour": only the forms that mean WITHIN (a bare "2 గంటలకు" / "2 ಗಂಟೆಗೆ" is two o'clock). A rule waits at most 120 minutes, so more hours say nothing.
_HALF = r"half\s+an|అర|आधे|आधा|ಅರ್ಧ"
_ONE = r"an?|one|1|ఒక|ఒకటి|एक|ಒಂದು"
_TWO = r"two|2|రెండు|दो|ಎರಡು"
_HOURS = re.compile(rf"(?:\b(?:within|in)\s+(?P<e>{_HALF}|{_ONE}|{_TWO})\s*(?:hours?|hrs?)\b)"
                    rf"|(?:(?P<i>{_HALF}|{_ONE}|{_TWO})?\s*(?:గంటల్లో|గంటలో|గంట\s*లోపు|గంట\s*లోపల|గంటలోపు|घंटे\s*(?:में|के\s*अंदर|के\s*भीतर)|ಗಂಟೆಯೊಳಗೆ|ಗಂಟೆ\s*ಒಳಗೆ|ಗಂಟೆಯಲ್ಲಿ))", _F)


def _hours_minutes(t: str) -> int | None:
    found = _HOURS.search(t)
    if found is None:
        return None
    word = (found.group("e") or found.group("i") or "1").strip()
    if re.fullmatch(_HALF, word, _F):
        return 30
    return 120 if re.fullmatch(_TWO, word, _F) else 60


def _minute(hour: str, minute: str | None, mark: str | None) -> int | None:
    h, m = int(hour), int(minute or 0)
    if h > 24:
        return None
    if mark is not None and h <= 12:
        h = (h % 12) + (12 if re.fullmatch(_PM, mark, _F) else 0)
    return h * 60 + m


def times_of(text: str) -> dict[str, int]:
    """{within_minutes?, from_minute?, to_minute?}: how soon to call and between which hours, only when the sentence says so. "10 to 6" is ten in the morning to six in the evening: a range that would end before it starts, or that has
    no word for the half of the day, is read as the working day."""
    t = " ".join(text.translate(_DIGITS).split())
    out: dict[str, int] = {}
    if (found := _AFTER.search(t)) is not None:
        n = int(found.group(1) or found.group(2))
        if 0 <= n <= 120:
            out["within_minutes"] = n
    elif (hours := _hours_minutes(t)) is not None:
        out["within_minutes"] = hours
    elif _NOW.search(t):
        out["within_minutes"] = 0
    for r in _RANGE.finditer(t):
        if r.group("b1") is None and r.group("a1") is None and r.group("b2") is None and r.group("a2") is None and not re.search(r"between|from|నుంచి|నుండి|से|ರಿಂದ|బజే|గంట|बजे|ಗಂಟೆ|o'?clock|:", t, _F):
            continue   # two bare numbers with nothing about time around them
        start = _minute(r.group("h1"), r.group("m1"), r.group("b1") or r.group("a1"))
        end = _minute(r.group("h2"), r.group("m2"), r.group("b2") or r.group("a2"))
        if start is None or end is None:
            continue
        if end <= start and end < 12 * 60:
            end += 12 * 60
        if start < end <= 24 * 60 and end - start >= 30:
            out.update(from_minute=start, to_minute=end)
            break
    return out
