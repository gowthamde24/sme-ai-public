# ruff: noqa: E501
"""Questions made from the job of a new employee (25 Dec 2026, EMPLOYEE_QUESTIONS). Pure: no I/O but the pack files, no model.

The owner writes "answers parents about admission": the closed list packages/packs/job_questions.json says what such a job is asked about (the fee, the last date, who decides). At most three are shown, never one the business has already
told. A job that only says "answer questions" takes the topics of the business type's own starter questions (faq.json); a job that needs no fact ("speak slowly") has none. No pack id is written here."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from app.packs.registry import default_directory

Lang = Literal["en", "te", "hi", "kn"]
AT_MOST = 3
PRICE = "price"   # its answer is an item and an amount in "What you sell": calls say prices only from there, never from the notes
GENERIC_FAQ = 5   # the first starter questions of every type are the same (hours, address, paying, cost, delivery): asked elsewhere, or not of this type


@dataclass(frozen=True)
class Topic:
    code: str
    ask: Mapping[str, str]
    eg: Mapping[str, str]
    known: tuple[str, ...]
    faq: tuple[str, ...]


@dataclass(frozen=True)
class Catalogue:
    general: tuple[str, ...]
    jobs: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]   # (words, topic codes)
    topics: Mapping[str, Topic]


EMPTY = Catalogue((), (), {})


def _norm(text: object) -> str:
    return unicodedata.normalize("NFC", str(text or "")).casefold().replace("\u200c", "").replace("\u200d", "")


@lru_cache(maxsize=4096)
def _pattern(word: str) -> re.Pattern[str]:
    said = _norm(word)
    if not said.isascii():
        return re.compile(r"(?<![\w\u0900-\u0dff])" + re.escape(said))   # from the start of a word: "రెంట్" (rent) also stands inside "పేరెంట్స్" (parents)
    whole = said.endswith(" ")   # "pay " is the word itself; "pay" also begins "payment"
    return re.compile(r"\b" + re.escape(said.strip()) + (r"\b" if whole else ""))


def _names(text: str, words: Sequence[str]) -> bool:
    return any(_pattern(w).search(text) for w in words)


@lru_cache(maxsize=4)
def catalogue(directory: Path | None = None) -> Catalogue:
    """The closed list; a file that is missing or cannot be read asks nothing."""
    folder = directory or default_directory()
    try:
        doc = json.loads((folder / "job_questions.json").read_text(encoding="utf-8")) if folder else {}
        topics = {t["code"]: Topic(t["code"], t["ask"], t["eg"], tuple(t["known"]), tuple(t.get("faq") or ())) for t in doc["topics"]}
        return Catalogue(tuple(doc["general"]), tuple((tuple(j["words"]), tuple(c for c in j["ask"] if c in topics)) for j in doc["jobs"]), topics)
    except (OSError, ValueError, KeyError, TypeError):
        return EMPTY


@lru_cache(maxsize=128)
def of_the_type(pack_id: str, directory: Path | None = None) -> tuple[str, ...]:
    """The topics of a business type's own starter questions, in their order."""
    folder = directory or default_directory()
    if folder is None or not re.fullmatch(r"[a-z0-9_]{1,60}", pack_id):
        return ()
    try:
        doc = json.loads((folder / pack_id / "faq.json").read_text(encoding="utf-8"))
        rows = doc if isinstance(doc, list) else next(v for v in doc.values() if isinstance(v, list))
        asked = [_norm(r["ask"]["en"]) for r in rows[GENERIC_FAQ:]]
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return ()
    every = catalogue(directory).topics.values()
    return tuple(dict.fromkeys(t.code for line in asked for t in every if _names(line, t.faq)))


def choose(job: str, pack_id: str, told: Sequence[str], leave_out: Collection[str] = (), directory: Path | None = None) -> list[Topic]:
    """At most three topics for this job. `told`: the lines the business has already given (notes, lists, hours); `leave_out`: topics that must not be asked."""
    listed, text = catalogue(directory), _norm(job)
    if not text.strip():
        return []
    named = [codes for words, codes in listed.jobs if _names(text, words)]
    order = [codes[i] for i in range(max(map(len, named), default=0)) for codes in named if i < len(codes)]   # a job about two things: the first question of each, then the second
    if _names(text, listed.general):
        order += of_the_type(pack_id, directory)
    said = _norm("\n".join(told))
    return [t for code in dict.fromkeys(order) if code not in leave_out and not _is_told(said, t := listed.topics[code])][:AT_MOST]


def _is_told(said: str, topic: Topic) -> bool:
    """A word of the topic, or the question itself with its answer (in any of the four languages), stands in what the business has told."""
    return _names(said, topic.known) or any(_norm(question) in said for question in topic.ask.values())


def asked(topic: Topic, language: str) -> dict[str, Any]:
    lang = language if language in topic.ask else "en"
    return {"code": topic.code, "kind": "price" if topic.code == PRICE else "text", "question": topic.ask[lang], "example": topic.eg[lang]}
