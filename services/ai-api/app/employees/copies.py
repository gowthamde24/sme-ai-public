# ruff: noqa: E501
"""A copy of the main assistant ("another assistant like Vijaya", 25 Dec 2026; migration 20261231998827). Pure functions.

`employee_runtime` gives the MAIN assistant's record of this moment under the copy's id and name, plus one key `copy` with what is the copy's own: voices, voice_gender, job, never_say, rules, and the main one's id and name.
So everything the shop knows and every rule is read live from the shop; only what stands in `copy` is changed here. A record without that key (every employee before this) passes through untouched.

A man also SPEAKS as a man: Hindi says it in the verb ("करता हूँ", not "करती हूँ"); `as_a_man` puts right what the model or a fixed line of ours says. In Telugu, Kannada and English the first person is the same for both."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

RULES = ("prices", "discounts", "refunds")
TONES = ("friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident")   # app/telephony/tone.py CHOICES (tests/test_employee_own.py holds them together)
# what a rule keeps out of the VOICE (code, app/talk_training/guard.py), in the four languages the app has; "prices" is held by the check of amounts instead
RULE_WORDS: dict[str, tuple[str, ...]] = {
    "discounts": ("discount", "concession", "డిస్కౌంట్", "తగ్గింపు", "डिस्काउंट", "छूट", "ಡಿಸ್ಕೌಂಟ್", "ರಿಯಾಯಿತಿ"),
    "refunds": ("refund", "money back", "రీఫండ్", "డబ్బు వాపసు", "रिफंड", "रिफ़ंड", "पैसे वापस", "ರೀಫಂಡ್", "ಹಣ ವಾಪಸ್"),
}
RULE_LINES = {
    "discounts": "Never offer, name or promise a discount, whoever asks: say the team will tell them.",
    "refunds": "Never promise a refund or money back: say the team will tell them.",
}


@dataclass(frozen=True)
class Own:
    """What the phone call needs of a copy beside the main assistant's values."""

    name: str
    man: bool
    no_discounts: bool


def is_copy(emp: Mapping[str, Any] | None) -> bool:
    return emp is not None and isinstance(emp.get("copy"), Mapping)


def main_again(emp: dict[str, Any] | None) -> dict[str, Any] | None:
    """EMPLOYEE_COPY is off: a copy's number is answered by the main assistant, as itself."""
    if emp is None or not is_copy(emp):
        return emp
    out = {k: v for k, v in emp.items() if k != "copy"}
    return {**out, "id": emp["copy"].get("main_id"), "name": emp["copy"].get("main_name")}


def own(emp: Mapping[str, Any] | None) -> Own | None:
    if emp is None or not is_copy(emp):
        return None
    mine = emp["copy"]
    return Own(name=str(emp.get("name") or "").strip(), man=mine.get("voice_gender") == "male", no_discounts="discounts" in _rules(mine))


def record(main: Mapping[str, Any], emp: Mapping[str, Any]) -> dict[str, Any]:
    """What `employee_runtime` answers for this copy, made from the rows a screen reads: for showing what a caller would hear before and after a change."""
    mine: dict[str, Any] = {"main_id": main.get("id"), "main_name": main.get("name"), "voice_gender": emp.get("voice_gender"), "job": emp.get("extra_instructions"), "never_say": emp.get("never_say") or [],
                            "rules": emp.get("copy_rules") or [], "voices": emp.get("voices") or {}}
    if emp.get("opening_line"):
        mine["greeting"] = emp["opening_line"]
    if emp.get("style"):
        mine["tone"] = emp["style"]
    return {**main, "id": emp.get("id"), "name": emp.get("name"), "copy": mine}


def _rules(mine: Mapping[str, Any]) -> list[str]:
    return [r for r in RULES if r in (mine.get("rules") or [])]


def no_prices(emp: Mapping[str, Any] | None) -> bool:
    """Does this copy have the rule "no prices"? Then no listed price reaches the model and the voice says no amount at all, the same as with the main switch."""
    return emp is not None and is_copy(emp) and "prices" in _rules(emp["copy"])


def never_words(mine: Mapping[str, Any]) -> list[str]:
    """The words the voice of this copy never says beside the shop's own list."""
    words = [str(w).strip() for w in mine.get("never_say") or [] if str(w).strip()]
    return [*words, *(w for r in _rules(mine) for w in RULE_WORDS.get(r, ()))]


# ---- the owner's own sentences -----------------------------------------------------------------------------------------------------------------------
_NOT = re.compile(r"\b(?:never|don'?t|do not|not|no|without|avoid|can'?t|cannot|must ?n[o']t)\b(?! (?:forget|hesitate))|వద్దు|కూడదు|చెప్పకు|చెప్పొద్దు|చెయ్యొద్దు|చేయొద్దు|ఇవ్వొద్దు|లేకుండా|(?<![\u0900-\u097f])(?:मत|नहीं|न|ना|कभी नहीं|बिना)(?![\u0900-\u097f])|ಬೇಡ|ಬಾರದು|ಬಾರ್ದು|ಕೂಡದು|ಇಲ್ಲದೆ", re.IGNORECASE)
_ABOUT = {
    "prices": re.compile(r"\b(?:prices?|rates?|costs?|amounts?|quotes?|quotations?|fees?)\b|ధర|రేటు|రేట్లు|ప్రైస్|ఫీజు|कीमत|क़ीमत|दाम|रेट|भाव|प्राइस|फीस|फ़ीस|ಬೆಲೆ|ದರ|ರೇಟ್|ಪ್ರೈಸ್|ಫೀಸ್|ಶುಲ್ಕ", re.IGNORECASE),
    "discounts": re.compile(r"\b(?:discounts?|concessions?)\b|డిస్కౌంట్|తగ్గింపు|डिस्काउंट|छूट|ಡಿಸ್ಕೌಂಟ್|ರಿಯಾಯಿತಿ", re.IGNORECASE),
    "refunds": re.compile(r"\brefunds?\b|\bmoney back\b|రీఫండ్|వాపస్|रिफंड|रिफ़ंड|पैसे वापस|ರೀಫಂಡ್|ವಾಪಸ್", re.IGNORECASE),
}


def rules_in(texts: Sequence[str]) -> list[str]:
    """The rules the owner wrote in their own words ("Never say a final price"): such a sentence must hold in what the voice says, not only in what the model is told, so it switches the rule on. Read when the employee is
    saved: the owner then sees the rule switched on. Too many is the safe side."""
    found: set[str] = set()
    for text in texts:
        for sentence in re.split(r"[.!?।;\n]+", unicodedata.normalize("NFC", text).replace("’", "'")):
            if _NOT.search(sentence):
                found.update(rule for rule, about in _ABOUT.items() if about.search(sentence))
    return [r for r in RULES if r in found]


# ---- the call's values -------------------------------------------------------------------------------------------------------------------------------
def _script(text: str) -> str:
    for letter in text:
        if letter.isalpha():
            return unicodedata.name(letter, "?").split(" ")[0]
    return ""


def greeting_of(text: str, main_name: str, name: str) -> str | None:
    """The shop's own greeting with the copy's name in it. None: the main assistant may be named in another script ("విజయ" for "Vijaya") and cannot be found for sure; the call then opens with the standard line and the right name."""
    if "{assistant}" in text or not main_name:
        return text
    swapped, n = re.subn(rf"(?<!\w){re.escape(main_name)}(?!\w)", lambda _m: name, text, flags=re.IGNORECASE)
    if n:
        return swapped
    scripts = {s for s in (_script(w) for w in re.findall(r"[^\W\d_]+", text)) if s}
    return text if _script(main_name) in scripts and len(scripts) == 1 else None


def apply(emp: Mapping[str, Any], sound_row: dict[str, Any] | None, training: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], str | None]:
    """(sound_row, training, name) for a copy: its own voices and its man's or woman's voice where it chose none; the shop's speed, style and everything else of the training."""
    from app.talk_training.guard import violates

    mine = emp["copy"]
    name = str(emp.get("name") or "").strip()
    row = {**(sound_row or {}), "choices": {str(k): str(v) for k, v in (mine.get("voices") or {}).items()}, "gender": "male" if mine.get("voice_gender") == "male" else "female"}
    train = dict(training)
    words = never_words(mine)
    if words:   # its own first: the instructions show the first twenty, the voice's check has them all
        seen = {w.casefold() for w in words}
        train["never_say"] = [*words, *[w for w in train.get("never_say") or [] if str(w).casefold() not in seen]]
    said = train.get("greeting")
    if isinstance(said, Mapping):
        main_name = str(mine.get("main_name") or "").strip()
        kept = {str(k): greeting_of(str(v), main_name, name) for k, v in said.items() if isinstance(v, str)}
        train["greeting"] = {k: v for k, v in kept.items() if v is not None and not violates(v, words)}   # (a kept opening is played without the voice's check)
    own_greeting = mine.get("greeting")   # its own first sentence (migration 20261231998837): instead of the shop's in that language, as it is written
    if isinstance(own_greeting, Mapping):
        shops = train.get("greeting")
        train["greeting"] = {**(shops if isinstance(shops, Mapping) else {}), **{str(k): v for k, v in own_greeting.items() if isinstance(v, str) and v.strip() and not violates(v, words)}}
    if mine.get("tone") in TONES:
        train["tone"] = mine["tone"]
    return row, train, name or None


def lines(emp: Mapping[str, Any], own_words_mark: str) -> list[str]:
    """What stands below the main assistant's lines in the instructions of a copy's call. The owner's words keep their mark: they never outrank the rules."""
    mine = emp["copy"]
    name, main_name = str(emp.get("name") or "").strip(), str(mine.get("main_name") or "").strip()
    out = []
    if main_name and main_name != name:
        out.append(f"{main_name} is the main assistant of this business, not you: where a text of the business calls the assistant {main_name}, you are {name}. You know everything {main_name} knows.")
    if mine.get("voice_gender") == "male":
        out.append("You speak with a man's voice: in Hindi always use a man's forms for yourself (करता हूँ, कर सकता हूँ, बता दूँगा, बोल रहा हूँ), never a woman's.")
    job = " ".join(str(mine.get("job") or "").split())
    if job:
        out.append("What you are here for is in the next line. Everything else a customer asks you answer as always, from the facts.")
        out.append(own_words_mark + job)
    out.extend(RULE_LINES[r] for r in _rules(mine) if r in RULE_LINES)
    return out


def named_opening(said: str, language: str, business: str, name: str) -> str:
    """The standard Telugu opening names only the business; a copy says its own name in it too, so that the caller hears which assistant answers."""
    if language != "te" or not name or name in said:
        return said
    return said.replace(f"{business} నుంచి AI అసిస్టెంట్ మాట్లాడుతున్నాను", f"{business} నుంచి {name}, AI అసిస్టెంట్ మాట్లాడుతున్నాను", 1).replace(f"{business} నుంచి మాట్లాడుతున్నాం", f"{business} నుంచి {name} మాట్లాడుతున్నాను", 1)


# ---- a man speaks as a man ---------------------------------------------------------------------------------------------------------------------------
_END = r"(?![\u0900-\u0963\u0970-\u097f])"
_AM = r"(\s+(?:हूँ|हूं))" + _END
_MAN: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"रही" + _AM), r"रहा\1"),
    (re.compile(r"ती" + _AM), r"ता\1"),                       # करती हूँ, सकती हूँ, बताती हूँ
    (re.compile(r"(?<![\u0900-\u097f])गई" + _AM), r"गया\1"),
    (re.compile(r"(ूँ|ूं|ऊँ|ऊं)गी" + _END), r"\1गा"),          # करूँगी, दूँगी, बताऊँगी: only the first person has this ending
    (re.compile(r"((?<![\u0900-\u097f])मैं(?![\u0900-\u097f])[^।.?!]*?)सकती" + _END + r"(?!\s*(?:है|हैं|हो|थी|थीं)" + _END + ")"), r"\1सकता"),
    (re.compile(r"(नहीं\s+(?:कह|बता)\s+)सकती" + _END + r"(?!\s*(?:है|हैं|हो|थी|थीं)" + _END + ")"), r"\1सकता"),   # (our own line leaves "मैं" out)
    (re.compile(r"((?<![\u0900-\u097f])मैं(?![\u0900-\u097f])[^।.?!]*?(?:नहीं|ही)\s+)पा(?:ई|यी)" + _END), r"\1पाया"),
    (re.compile(r"((?<![\u0900-\u097f])मैं(?![\u0900-\u097f])[^।.?!]*?)समझी" + _END), r"\1समझा"),
    (re.compile(r"बोलतेय" + _END), "बोलतोय"),
)


def as_a_man(text: str) -> str:
    """The same sentence said by a man about himself. What is said about or to somebody else ("आप आ सकती हैं", "हमारी टीम कॉल करेगी") stays."""
    for pattern, instead in _MAN:
        text = pattern.sub(instead, text)
    return text
