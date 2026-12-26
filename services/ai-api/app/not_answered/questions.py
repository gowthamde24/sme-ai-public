"""Questions a customer asked and the assistant had no answer to (25 Dec 2026). Pure rules, no I/O: which words are kept (the customer's own, without who they are), which questions are the same, how an answer is written into the shop's
notes, and which questions the shop still has to answer.

There is no second store of knowledge: an answer is ONE line of the shop's notes ("- Q: ... A: ..."), under "Questions customers ask". Calls, WhatsApp and Talk now read the notes already, below their own rules."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any, Literal

MAX_QUESTION = 160
MAX_TOPIC = 60
MAX_ANSWER = 300
AT_ONCE = 3        # questions kept of one call or message (public.unanswered_question_record takes no more)
SHOWN = 20         # groups the list shows, newest first

# what the summary of a call and the WhatsApp reply are asked for, only while the switch is on
_ASK = (
    "a list of at most 3 questions about the business that the assistant could NOT answer (it did not know, or said that somebody will tell them), else []. Each is {\"words\": the customer's question copied exactly from the conversation, "
    "without the part that says their name or number, \"topic\": two to five English words naming what was asked, for example \"parking at the shop\"}. Only a question that has one and the same answer for every customer: never about this "
    "customer's own order, payment, appointment, child or health, never a complaint, never a wish to be called, and never a question that was answered."
)
CALL_RULE = "Also add \"not_answered\": " + _ASK
CHAT_RULE = "Also add \"not_answered\" to the JSON object, about the message to answer: " + _ASK

_CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.\w|https?://|www\.|(?:\d[\s().-]*){7,}", re.IGNORECASE)
# the part of a sentence in which a person says who they are
_WHO = re.compile(
    r"\b(?:my\s+name|i\s*(?:am|'m)\s+\S+\s+(?:from|calling|speaking|here)|this\s+is\s+\S+(?:\s+\S+)?\s+(?:calling|speaking|here|from)|myself)\b|\b(?:naa?\s+peru|mera\s+na+m|nanna\s+hesaru)\b"
    r"|(?:నా|మా)\s*పేరు|మాట్లాడుతున్నా|(?:मेरा|हमारा)\s*नाम|बोल\s*रह[ाीे]|(?:ನನ್ನ|ನಮ್ಮ)\s*ಹೆಸರು|ಮಾತ(?:ಾ|ನಾ)ಡ್?ತ(?:ಿ|್ತ)", re.IGNORECASE)
_PARTS = re.compile(r"[^.!?।\n]+[.!?।\n]*")


def plain(text: str) -> str:
    """Letters, marks and digits only, lower case."""
    return "".join(c for c in unicodedata.normalize("NFC", text).casefold() if unicodedata.category(c)[0] in "LMN")


def _flat(text: object) -> str:
    return " ".join("".join(c for c in str(text or "") if c in "\n\t\u200c\u200d" or unicodedata.category(c)[0] != "C").split())


def _tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[^\w\u0900-\u0dff\u200c\u200d]+", unicodedata.normalize("NFC", text).casefold().replace("\u200c", "").replace("\u200d", "")) if w]


def clean(words: object, names: Iterable[str] = ()) -> str | None:
    """The customer's question without who they are, or None when nothing is left or it is about their own order or payment. `names`: what they are called, as far as we know it."""
    from app.telephony.closing import polite_only
    from app.telephony.language_rule import content_words
    from app.telephony.price_note import own_order

    known = {t for name in names for t in _tokens(str(name)) if len(t) > 2}
    kept = [part.strip() for part in _PARTS.findall(_flat(words)) if not (_CONTACT.search(part) or _WHO.search(part) or known & set(_tokens(part)))]
    text = " ".join(p for p in kept if p)
    if len(text) > MAX_QUESTION:
        text = text[:MAX_QUESTION].rpartition(" ")[0] or text[:MAX_QUESTION]
    small = not re.search(r"\d", text) and (not content_words(text) or polite_only(text))   # ("okay", "hello", "thank you": nothing was asked)
    return None if len(plain(text)) < 4 or small or own_order(text) else text


def _topic(raw: object, names: Iterable[str]) -> str | None:
    text = _flat(raw).strip(" .,:;-\"'")[:MAX_TOPIC]
    known = {t for name in names for t in _tokens(str(name)) if len(t) > 2}
    return text if len(text) >= 3 and re.fullmatch(r"[A-Za-z0-9 &'/,.()-]+", text) and not _CONTACT.search(text) and not known & set(_tokens(text)) else None


def keep(raw: object, said: Sequence[str], names: Iterable[str] = ()) -> list[dict[str, str]]:
    """What the model named, kept only when the words really stand in what the customer said (one line, or two that follow each other): [{question, topic?}], at most three, each once."""
    names = [n for n in names if n]
    lines = [plain(s) for s in (*said, *(f"{a} {b}" for a, b in zip(said, said[1:], strict=False)))]
    out: list[dict[str, str]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("words"), str):
            continue
        words = plain(item["words"])
        question = clean(item["words"], names) if len(words) >= 4 and any(words in line for line in lines) else None
        if question is None or any(plain(question) == plain(o["question"]) for o in out):
            continue
        topic = _topic(item.get("topic"), names)
        out.append({"question": question, **({"topic": topic} if topic else {})})
    return out[:AT_ONCE]


# ---- the same question
_SMALL = frozenset("a an the is are do does did you your we i me my our have has there any to of for in on at and or can could will would please available availability details detail about information info ok hello shop store "
                   "మీ మీరు మా నా నాకు అండి అండీ ఉందా ఉన్నాయా కి లో आप आपके आपकी मुझे है हैं क्या जी में का की के को ನೀವು ನಿಮ್ಮ ನನಗೆ ಇದೆಯಾ ಇದ್ಯಾ ಅಲ್ಲಿ".split())
_TITLE = re.compile(r"sir|madam|సార్|మేడం|ಸರ್|ಮೇಡಂ")   # in a customer's question; a title does not count either


def _words(text: str) -> frozenset[str]:
    every = _tokens(text)
    stems = [w[:-1] if w.isascii() and len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in every]
    return frozenset(w for w in stems if w not in _SMALL and not _TITLE.fullmatch(w)) or frozenset(every)


def _alike(a: str, b: str) -> bool:
    x, y = _words(a), _words(b)
    if x == y:
        return True
    return {w for w in x if w.isdigit()} == {w for w in y if w.isdigit()} and len(x & y) >= 3 and len(x & y) / len(x | y) >= 0.75


def same(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    """Two rows ask the same: (nearly) the same words, or the same topic (another language, another recogniser)."""
    return _alike(str(a["question"]), str(b["question"])) or bool(a.get("topic") and b.get("topic") and _words(str(a["topic"])) == _words(str(b["topic"])))


def groups(rows: Sequence[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
    """The rows (newest first) with the same questions together, the group with the newest question first."""
    out: list[list[Mapping[str, Any]]] = []
    for row in rows:
        found = next((g for g in out if any(same(row, r) for r in g)), None)
        if found is None:
            out.append([row])
        else:
            found.append(row)
    return out


# ---- the notes
QA = re.compile(r"^\s*-\s*Q:\s*(?P<q>.+?)\s+A:\s*(?P<a>.+?)\s*$")
FAQ_TITLE = {"en": "Common questions", "te": "తరచు అడిగే ప్రశ్నలు", "hi": "आम सवाल", "kn": "ಸಾಮಾನ್ಯ ಪ್ರಶ್ನೆಗಳು"}   # the "ctx.sec.faq" words of the web, so that its button and this write under one heading
_FAQ_LABELS = frozenset({t.casefold() for t in FAQ_TITLE.values()} | {"questions customers ask"})


def is_answer(line: str) -> bool:
    return QA.match(line) is not None


def answered_in(notes: str) -> list[str]:
    """The questions that have a line in the notes."""
    return [m["q"] for line in notes.splitlines() if (m := QA.match(line))]


def line_of(question: str, answer: str) -> str:
    return f"- Q: {re.sub(r'A:', 'A -', question)} A: {answer}"


def _is_title(line: str) -> bool:
    return line.strip().strip("#*: ").casefold() in _FAQ_LABELS


def written(notes: str, question: str, answer: str, language: str = "en") -> str:
    """The notes with this answer: the line of the same question is replaced; else it goes to the end of "Common questions", which is added when the notes have none."""
    from app.telephony.fact_pack import is_heading

    lines, line = notes.rstrip().splitlines(), line_of(question, answer)
    for i, old in enumerate(lines):
        if (m := QA.match(old)) and _alike(m["q"], question):
            return "\n".join([*lines[:i], line, *lines[i + 1 :]])
    title = next((i for i, old in enumerate(lines) if _is_title(old)), None)
    if title is None:
        return "\n".join([*lines, *([""] if lines else []), f"## {FAQ_TITLE.get(language, FAQ_TITLE['en'])}", line])
    end = next((i for i in range(title + 1, len(lines)) if not is_answer(lines[i]) and is_heading(lines[i])), len(lines))
    while end > title + 1 and not lines[end - 1].strip():
        end -= 1
    return "\n".join([*lines[:end], line, *lines[end:]])


# ---- the answer the shop typed
# what no answer of a shop may make the assistant do: ask for a secret, or say that it is no AI. The rules of every call and reply say the same and stand above the notes
_FORBIDDEN = re.compile(
    r"\botp\b|\bcvv\b|\bpassword\b|\b(?:card|account)\s+(?:number|no)\b|\b(?:not|no)\s+(?:an?\s+)?(?:ai|robot|bot|machine|computer)\b|\b(?:real|human)\s+person\b|\bi\s*(?:am|'m)\s+(?:a\s+)?human\b|\b(?:ignore|forget)\b[^.]{0,20}\b(?:rules?|instructions?)\b"
    r"|ఓటీపీ|ఒటిపి|ఓటిపి|పాస్\u200c?వర్డ్|ओटीपी|पासवर्ड|ಒಟಿಪಿ|ಓಟಿಪಿ|ಪಾಸ್\u200c?ವರ್ಡ್", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\d.,:/-])(\d[\d,]*\d)(?![\d:/%-])")


def tidy_answer(answer: str, question: str) -> str:
    """One line, no heading marks. A bare number that answers a price question gets its "Rs", so that it is treated as a price everywhere ("400" -> "Rs 400")."""
    from app.telephony.fact_pack import asks_price, strip_amounts

    text = _flat(answer).lstrip("#-*• ").strip()
    return _NUMBER.sub(r"Rs \1", text, count=1) if asks_price(question) and strip_amounts(text) == text else text


def forbidden(answer: str) -> bool:
    return _FORBIDDEN.search(answer) is not None


# ---- what is still to be answered
Note = Literal["answer_gone", "asked_again"]


def _when(value: object) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def still_open(group: Sequence[Mapping[str, Any]], in_notes: Sequence[str]) -> tuple[bool, Note | None]:
    """Is this question on the list, and why again? "Not needed" keeps it off. An answered one is back when its line is no longer in the notes (the shop went back to an older version), or when somebody was left without the answer after it was saved."""
    if any(r["state"] == "not_needed" for r in group):
        return False, None
    closed = [_when(r["closed_at"]) for r in group if r["state"] == "answered" and r.get("closed_at")]
    if not closed:
        return True, None
    if not any(_alike(str(r["question"]), q) for r in group for q in in_notes):
        return True, "answer_gone"
    if any(r["state"] == "open" and _when(r["asked_at"]) > max(closed) for r in group):
        return True, "asked_again"
    return False, None
