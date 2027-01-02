"""Ready-made WhatsApp templates for schools (2 Jan 2027): six kinds × en / te / hi / kn, sent to Meta on the SCHOOL's own account. DRAFT words until the owner has read them
(reports/school-templates-2jan.md holds the same texts for him; a test keeps the two equal).

Each template has numbered blanks {{1}}..{{n}}; `blanks` says which of our fields fills each number, in number order (the numbers follow the sentence, so the same number can mean another field in
another language). The API shows and takes the words with NAMED blanks ({school}, {date} ...) and numbers them per language itself. Meta approves every language on its own.
A school may change the words of a refused one ("Change the wording"): every blank must stay, nothing else is checked here."""

from __future__ import annotations

import re
from typing import Any, Final, Literal

Kind = Literal["fee_due", "exam", "event", "holiday", "ptm", "info"]
Lang = Literal["en", "te", "hi", "kn"]
KINDS: Final[tuple[str, ...]] = ("fee_due", "exam", "event", "holiday", "ptm", "info")
LANGUAGES: Final[tuple[str, ...]] = ("en", "te", "hi", "kn")
FIELDS: Final[tuple[str, ...]] = ("school", "class", "date", "time", "place", "amount", "due_date", "text")
MAX_BODY: Final[int] = 1024   # Meta's limit for a template body
# what fills `class` when a message goes to the whole school (the blank then reads naturally: "Exams for all classes", "అన్ని classes కి exams")
WHOLE_SCHOOL: Final[dict[str, str]] = {"en": "all classes", "te": "అన్ని classes", "hi": "सभी classes", "kn": "ಎಲ್ಲಾ classes"}

_STOP = {
    "en": "Reply STOP to stop these messages.",
    "te": "ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.",
    "hi": "ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।",
    "kn": "ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.",
}
_HELLO = {"en": "Hello from {{1}}.", "te": "నమస్తే, {{1}} నుండి మెసేజ్.", "hi": "नमस्ते, {{1}} की ओर से मैसेज।", "kn": "ನಮಸ್ಕಾರ, {{1}} ಇಂದ ಮೆಸೇಜ್."}

# (kind, language) -> (the words between the greeting and the stop line, the blanks in number order)
_MIDDLE: Final[dict[tuple[str, str], tuple[str, tuple[str, ...]]]] = {
    ("fee_due", "en"): ("This is a reminder that the fee of Rs {{2}} is due on {{3}}. If you have already paid, please ignore this message.", ("school", "amount", "due_date")),
    ("fee_due", "te"): ("మీ పిల్లల fee Rs {{2}}, {{3}} లోపు కట్టాలి. ఇప్పటికే కట్టి ఉంటే, ఈ మెసేజ్ పట్టించుకోకండి.", ("school", "amount", "due_date")),
    ("fee_due", "hi"): ("आपके बच्चे की fee Rs {{2}}, {{3}} तक जमा करनी है। अगर आपने पहले ही जमा कर दी है, तो इस मैसेज को छोड़ दीजिए।", ("school", "amount", "due_date")),
    ("fee_due", "kn"): ("ನಿಮ್ಮ ಮಗುವಿನ fee Rs {{2}}, {{3}} ಒಳಗೆ ಕಟ್ಟಬೇಕು. ಈಗಾಗಲೇ ಕಟ್ಟಿದ್ದರೆ, ಈ ಮೆಸೇಜ್ ಬಿಟ್ಟುಬಿಡಿ.", ("school", "amount", "due_date")),
    ("exam", "en"): ("Exams for {{2}} start on {{3}}. Details: {{4}}.", ("school", "class", "date", "text")),
    ("exam", "te"): ("{{2}} కి exams {{3}} నుండి మొదలవుతాయి. వివరాలు: {{4}}.", ("school", "class", "date", "text")),
    ("exam", "hi"): ("{{2}} के exams {{3}} से शुरू होंगे। जानकारी: {{4}}।", ("school", "class", "date", "text")),
    ("exam", "kn"): ("{{2}} ಗೆ exams {{3}} ಇಂದ ಶುರು ಆಗುತ್ತವೆ. ವಿವರ: {{4}}.", ("school", "class", "date", "text")),
    ("event", "en"): ("{{2}} is on {{3}} at {{4}}. Place: {{5}}. Please do come.", ("school", "text", "date", "time", "place")),
    ("event", "te"): ("{{2}} న {{3}} కి {{4}} లో {{5}} ఉంది. మీరు తప్పకుండా రండి.", ("school", "date", "time", "place", "text")),
    ("event", "hi"): ("तारीख: {{2}}, समय: {{3}}, जगह: {{4}}। {{5}} में आप ज़रूर आइए।", ("school", "date", "time", "place", "text")),
    ("event", "kn"): ("{{2}} ರಂದು {{3}} ಕ್ಕೆ {{4}} ಅಲ್ಲಿ {{5}} ಇದೆ. ದಯವಿಟ್ಟು ಬನ್ನಿ.", ("school", "date", "time", "place", "text")),
    ("holiday", "en"): ("{{2}} is a holiday. Details: {{3}}.", ("school", "date", "text")),
    ("holiday", "te"): ("{{2}} న సెలవు. వివరాలు: {{3}}.", ("school", "date", "text")),
    ("holiday", "hi"): ("{{2}} को छुट्टी है। जानकारी: {{3}}।", ("school", "date", "text")),
    ("holiday", "kn"): ("{{2}} ರಂದು ರಜೆ ಇದೆ. ವಿವರ: {{3}}.", ("school", "date", "text")),
    ("ptm", "en"): ("There is a parents' meeting for {{2}} on {{3}} at {{4}}. Place: {{5}}. Please do come.", ("school", "class", "date", "time", "place")),
    ("ptm", "te"): ("{{2}} పిల్లల parents meeting {{3}} న {{4}} కి ఉంది. ఎక్కడ: {{5}}. మీరు తప్పకుండా రండి.", ("school", "class", "date", "time", "place")),
    ("ptm", "hi"): ("{{2}} के बच्चों की parents meeting है। तारीख: {{3}}, समय: {{4}}, जगह: {{5}}। आप ज़रूर आइए।", ("school", "class", "date", "time", "place")),
    ("ptm", "kn"): ("{{2}} ಮಕ್ಕಳ parents meeting {{3}} ರಂದು {{4}} ಕ್ಕೆ ಇದೆ. ಎಲ್ಲಿ: {{5}}. ದಯವಿಟ್ಟು ಬನ್ನಿ.", ("school", "class", "date", "time", "place")),
}
# info: the greeting and the class share one sentence
_INFO: Final[dict[str, str]] = {
    "en": "Hello from {{1}}. A message for {{2}}: {{3}}.",
    "te": "నమస్తే, {{1}} నుండి {{2}} కోసం మెసేజ్: {{3}}.",
    "hi": "नमस्ते, {{1}} की ओर से {{2}} के लिए मैसेज: {{3}}।",
    "kn": "ನಮಸ್ಕಾರ, {{1}} ಇಂದ {{2}} ಗಾಗಿ ಮೆಸೇಜ್: {{3}}.",
}


def ready(kind: str, language: str) -> tuple[str, tuple[str, ...]]:
    """Our ready-made words and blanks for this kind and language (KeyError for anything else)."""
    if kind not in KINDS or language not in LANGUAGES:
        raise KeyError((kind, language))
    if kind == "info":
        return f"{_INFO[language]} {_STOP[language]}", ("school", "class", "text")
    middle, blanks = _MIDDLE[(kind, language)]
    return f"{_HELLO[language]} {middle} {_STOP[language]}", blanks


_NUMBERED = re.compile(r"\{\{([1-9])\}\}")
_NAMED = re.compile(r"\{([A-Za-z_]+)\}")   # {School} is an unknown blank, not a stray brace
_INVISIBLE = re.compile("[\u200b\u2060\ufeff\u2028\u2029\u00ad]")   # zero-width and line-separator characters (U+200C/U+200D stay: Indic words need them)


def named(body: str, blanks: list[str] | tuple[str, ...]) -> str:
    """The words as the school reads and writes them: {school}, {date} ... instead of {{1}}, {{2}} (the numbers mean another field in another language)."""
    return _NUMBERED.sub(lambda m: "{" + blanks[int(m.group(1)) - 1] + "}", body)


def numbered(text: str) -> tuple[str, tuple[str, ...]]:
    """Named words -> Meta's form: the blanks numbered in the order they stand, and which field each number is. Call only after wording_problem said None."""
    order: list[str] = []

    def number(m: re.Match[str]) -> str:
        order.append(m.group(1))
        return "{{" + str(len(order)) + "}}"

    return _NAMED.sub(number, text.strip()), tuple(order)


def ready_named(kind: str, language: str) -> str:
    body, blanks = ready(kind, language)
    return named(body, blanks)


def wording_problem(text: str, required: tuple[str, ...] | list[str]) -> str | None:
    """Why the school's words cannot be saved (the closed code), or None. Every required blank ({school}, {date} ...) exactly once, in any order, no other blank; never at the start or the end,
    never two side by side; no stray brace, control character or empty line. Nothing else is checked here (the words are the school's)."""
    body = text.strip()
    found = _NAMED.findall(body)
    if not body or not _NAMED.sub("", body).strip(" .,:;-–!?।\n\t"):
        return "template_empty"
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", body) or _INVISIBLE.search(body) or re.search(r"\n[^\S\n]*\n", body) or "{" in _NAMED.sub("", body) or "}" in _NAMED.sub("", body):
        return "template_not_clean"
    if any(f not in required for f in found):
        return "template_blank_unknown"
    if len(found) != len(set(found)):
        return "template_blank_twice"
    if set(found) != set(required):
        return "template_blank_missing"
    if re.match(r"^\{[A-Za-z_]+\}", body) or re.search(r"\{[A-Za-z_]+\}$", body) or re.search(r"\}\s*\{", body):
        return "template_blank_at_edge"
    if len(numbered(body)[0]) > MAX_BODY:
        return "template_too_long"
    return None


# one example value per field and language, for Meta's review (Meta asks for an example of every blank)
_SAMPLE: Final[dict[str, dict[str, str]]] = {
    "school": {"en": "Sri Vidya School", "te": "Sri Vidya School", "hi": "Sri Vidya School", "kn": "Sri Vidya School"},
    "class": {"en": "Class 5 A", "te": "Class 5 A", "hi": "Class 5 A", "kn": "Class 5 A"},
    "date": {"en": "12 January", "te": "12 జనవరి", "hi": "12 जनवरी", "kn": "12 ಜನವರಿ"},
    "time": {"en": "10:30 AM", "te": "10:30 AM", "hi": "10:30 AM", "kn": "10:30 AM"},
    "place": {"en": "the school hall", "te": "school hall", "hi": "school hall", "kn": "school hall"},
    "amount": {"en": "2500", "te": "2500", "hi": "2500", "kn": "2500"},
    "due_date": {"en": "15 January", "te": "15 జనవరి", "hi": "15 जनवरी", "kn": "15 ಜನವರಿ"},
    "text": {"en": "Please bring the hall ticket", "te": "hall ticket తప్పకుండా తీసుకురండి", "hi": "hall ticket ज़रूर लाइए", "kn": "hall ticket ತಪ್ಪದೆ ತನ್ನಿ"},
}


def meta_components(template: dict[str, Any]) -> list[dict[str, Any]]:
    """What Meta is sent for a school template: its BODY with one example per blank, in number order (utility: no button)."""
    language = str(template["language"])
    samples = [_SAMPLE[field].get(language, _SAMPLE[field]["en"]) for field in template["blanks"]]
    return [{"type": "BODY", "text": template["body"], "example": {"body_text": [samples]}}]
