"""The model's own notes are never spoken (24 Dec 2026, gate C: 2 of 197 replies began with "Caller is asking in Hindi, so I reply in Hindi. The facts say ... So I must not say it is there."). The voice model is asked
with its thinking switched off (conversation/providers.py: the wait for the first sound), and a model that may not think in private sometimes thinks aloud. Two things stop it: one RULE at the end of the instructions,
and `only_spoken`, which takes such sentences out of the stream before the voice, the captions and the transcript. Only counts are kept, never the words."""

# ruff: noqa: E501
from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator, Callable
from typing import Any

from app.conversation.parts import StreamingLlm

log = logging.getLogger("app.conversation.own_thoughts")

RULE = "ONLY THE WORDS THEY SHALL HEAR: write nothing but what the person is to hear or read. Never write notes, reasons, plans, or remarks about their language, the facts or these instructions."

HOLD_CHARS = 60   # in an English call: as long as the goodbye filter holds a sentence anyway (telephony/closing.py), so no reply starts later
MIN_WORDS = 4
_INDIAN = re.compile(r"[\u0900-\u0963\u0966-\u0d7f]")   # (not the danda, a full stop)
_LANGUAGE = r"(?:telugu|hindi|kannada|english|tamil|malayalam|marathi)"
_END = re.compile(r"[.?!\u0964\u2026]+[\"')\u201d\u2019]*(?=\s)|\n")
_ENDED = re.compile(r"[.?!\u0964\u2026]+[\"')\u201d\u2019]*$")
_COLON = re.compile(r":(?=\s)")
_SHORT_FORM = re.compile(r"(?:\b(?:rs|no|mr|mrs|ms|dr|st|vs|e\.g|i\.e|a\.m|p\.m)|రూ|रु|ರೂ)\.$", re.IGNORECASE)
# what somebody SAYS: "the customer has to pay", "needs to bring the bill", "may exchange it" are the shop's rules, and are spoken (review, 24 Dec 2026). In doubt a sentence is spoken
_VERB = (r"(?:(?:(?:is|was)\s+|has\s+|had\s+)?(?:just\s+|also\s+|now\s+)?(?:asks|asked|asking|says|said|saying|speaks|spoke|spoken|speaking|wrote|writing|written|requested|requesting|calling|mentioned|repeated|greeted)|"
         r"wants\s+to\s+know|wanted\s+to\s+know|seems|sounds|did\s*n[o']?t\s+(?:ask|say|mention|specify)|has\s*n[o']?t\s+(?:asked|said|mentioned|specified))")

# about the call itself: never said to a person
_NOTES = [
    r"\buser(?:'s)?\s+(?:" + _VERB + r"|language|question|message)\b",
    r"\b(?:the|these|approved|given)\s+(?:approved\s+)?facts\s+(?:say|says|show|list|state|mention|only|do not|don'?t|give|are|have|above)\b|\b(?:according to|per|based on|in|from) the (?:approved )?facts\b(?! i have)",
    r"\bso,?\s+i(?:'ll| will| should| must)?\s+(?:reply|respond|answer)\b",
    r"^\W*(?:so,?\s+|then\s+|now\s+)?(?:reply|respond|answer)(?:ing)?\s+(?:only\s+)?in\s+" + _LANGUAGE,
    r"^\W*(?:the\s+)?" + _LANGUAGE + r"\s+(?:is\s+|was\s+)?requested\b",
    r"\b(?:asked|asks|asking|wrote|written|writing|reply|respond|answer|speaks|spoke)\b[^.]*\bin\s+" + _LANGUAGE + r"\s+script\b|\b(?:the|their)\s+language\s+is\s+" + _LANGUAGE,
    r"\bthey(?:'ve| have)?\s+(?:asked|wrote|spoke)\b[^.]*\bin\s+" + _LANGUAGE,
    r"\b(?:(?:my|the|these)\s+(?:system\s+)?prompt|(?:my|these|the system|system)\s+(?:instructions|rules))\s+(?:say|says|state|states|require|tell|tells|don'?t|do not)\b",
]
_CALLER = [
    r"\bcaller(?:'s)?\s+(?:" + _VERB + r"|language|question)\b",
    r"^\W*(?:so,?\s+|also,?\s+|now,?\s+|okay,?\s+|wait,?\s+)?(?:the\s+|this\s+)?customer(?:'s)?\s+" + _VERB + r"\b",
    r"\b(?:asked|asking|wrote)\s+in\s+" + _LANGUAGE + r"\b|\bthe\s+person\s+is\s+(?:asking|speaking|calling)\b",
]
# may also be said TO somebody: not when the sentence speaks to them, names who follows up, or asks
_TO_SELF = [
    r"\bi\s+(?:must|should)\s+not\b|\bi\s+(?:mustn'?t|shouldn'?t)\b",
    r"\bi\s+(?:should|must|need to|have to)\s+(?:also\s+|now\s+|only\s+)?(?:keep|avoid|reply|respond|write|use|stick)\b",
    r"\bi(?:'ll| will)?\s+(?:reply|respond|answer)\s+(?:only\s+)?in\s+" + _LANGUAGE,
    r"(?:^\W*(?:so,?\s+|also,?\s+)?|\b(?:should|must|to)\s+(?:also\s+)?)keep\s+(?:it|this|the reply|my reply|the answer|my answer)\s+(?:short|brief)\b",
    r"(?:^\W*|[.,;\u2026\u2014-]\s*)wait\b[,.\s\u2026]+(?:(?:the|this)\s+(?:caller|customer|user|person|question|language|facts)|i\s+(?:must|should|need|reply|answer)|they|actually|no)\b",
]
_MORE_TO_SELF = [
    r"\bi\s+(?:should|must|need to)\s+(?:also\s+|now\s+|only\s+)?(?:say(?!,)|state|give|claim|promise|answer|ask|follow|be\s+(?:short|brief|careful|gentle))\b",
    r"^(?!\W*(?:if|when|every|one|our|any|each)\b).*\b(?:the|this)\s+customer(?:'s)?\s+" + _VERB + r"\b",
]   # (in a Telugu, Hindi or Kannada call an English sentence is rare: a wider look)
_TO_THEM = re.compile(r"\b(?:you|your|yours|please|owner|team|ai)\b|\?", re.IGNORECASE)


# (25 Dec 2026, gate D, jkn-04: "Blouse fabric price per metre isn't in my facts, so I should say I'll ask the owner. Also we don't stitch blouses ourselves. Keep to two short sentences. నమస్కారం అండీ. ...") Notes that no
# phrase knows stand BEFORE the answer: in a Telugu, Hindi or Kannada phone call whole sentences of plain English go when words in an Indian script follow them. Four words, two of these little ones, one of the two a pronoun
# or a verb: names, items, prices, opening days ("Monday to Saturday, 10:30 am to 8:30 pm.") have none
SCRIPT_LANGUAGES = frozenset({"te", "hi", "kn"})
_SAYING = frozenset("i we you they he she it is are am was were be been should must will would shall can cannot could may might do does did have has had don doesn didn isn aren wasn won need keep let".split())
_LITTLE = _SAYING | frozenset("the a an so to of in on at for and or but not no my our your their its this that these those there with from by if as also about what when which who how because any then per".split())
_CLOCK_AND_MONTH = re.compile(r"\d\s*[ap]m\b|\d(?:st|nd|rd|th)?\s+may\b|\bmay\s+\d|\bcan\W+can\b", re.IGNORECASE)   # "10:30 am", "12 May", a can-can skirt: no verbs
_FAREWELL = re.compile(r"^\W*(?:(?:okay|ok|sure|alright)\W+)?(?:thank|thanks|have an?\s+(?:good|nice|great|lovely|wonderful)|good\s+(?:morning|afternoon|evening|night|day)|see you)\b", re.IGNORECASE)
# the same notes in an English phone call: these two only ("it isn't in my facts" alone may be said to a customer)
_ENGLISH_CALL = re.compile(r"\bso,?\s+i\s+should\s+say\s+(?:i'll|that)\b(?!.*\?)|^\W*(?:so,?\s+|also,?\s+)?keep\s+(?:it\s+)?to\s+(?:\w+\s+){0,2}short\s+sentences?\b", re.IGNORECASE)
_ENGLISH_CALL_BEGUN = re.compile(r"\bso?,?$|\bso,?\s+(?:i(?:\s+(?:s\w*(?:\s+(?:s\w*(?:\s+\S*)?)?)?)?)?)?$", re.IGNORECASE)   # "so I should say I'l": held a few letters longer than HOLD_CHARS


def plain_english(sentence: str) -> bool:
    """A whole sentence in Latin letters only that SAYS something in English (not a name, an item, a price, opening days, a thank-you)."""
    if any(ch.isalpha() and not ch.isascii() for ch in sentence) or _FAREWELL.search(sentence):
        return False
    words = [w.split("'")[0].lower() for w in re.findall(r"[A-Za-z][A-Za-z']*", _CLOCK_AND_MONTH.sub(" ", sentence.replace("\u2019", "'")))]
    return len(words) >= MIN_WORDS and sum(w in _LITTLE for w in words) >= 2 and any(w in _SAYING for w in words)


def _rx(parts: list[str]) -> re.Pattern[str]:
    return re.compile("|".join(parts), re.IGNORECASE)


_SURE, _SURE_OWNER, _SELF, _SELF_WIDE = _rx(_NOTES + _CALLER), _rx(_NOTES), _rx(_TO_SELF), _rx(_TO_SELF + _MORE_TO_SELF)
_SHORT = re.compile(r"^\W*(?:so,?\s+)?(?:reply|respond|answer)(?:ing)?\s+(?:only\s+)?in\s+" + _LANGUAGE + r"[\s.!\u2026]*$", re.IGNORECASE)


def is_thought(sentence: str, language: str, *, owner: bool = False, phone: bool = False) -> bool:
    """A sentence of four or more words, none in an Indian letter, that talks ABOUT the call. `owner`: the listener is the shop's own team, who may well hear about customers and callers. `phone`: a call."""
    if _INDIAN.search(sentence):
        return False
    plain = sentence.replace("\u2019", "'")
    if _SHORT.search(plain):
        return True
    if len(re.findall(r"[A-Za-z][A-Za-z']*", plain)) < MIN_WORDS:
        return False
    if (_SURE_OWNER if owner else _SURE).search(plain) or (phone and language == "en" and _ENGLISH_CALL.search(plain)):
        return True
    return _TO_THEM.search(plain) is None and (_SELF if language == "en" or owner else _SELF_WIDE).search(plain) is not None


def _first_end(text: str) -> int | None:
    """Where the first sentence ends; a colon ends one only while it is all English ("The caller asks in Telugu: రేపు ...")."""
    ends = [m.end() for m in _END.finditer(text) if not _SHORT_FORM.search(text[: m.end()])][:1]
    colon = _COLON.search(text)
    if colon is not None and not _INDIAN.search(text[: colon.end()]):
        ends.append(colon.end())
    return min(ends, default=None)


def has_thoughts(text: str, language: str) -> bool:
    """For a written reply that is looked at whole."""
    while (end := _first_end(text)) is not None:
        if is_thought(text[:end], language):
            return True
        text = text[end:]
    return is_thought(text, language)


async def only_spoken(pieces: AsyncIterator[str], language: str, cut: Callable[[], None], *, owner: bool = False, keep: str = "", phone: bool = False) -> AsyncIterator[str]:
    """`_spoken`, with every full stop passed on together with what follows it: the filters behind this one (the goodbye, the announced language) find the end of a sentence by its full stop AND the blank."""
    held = ""
    sentences = _spoken(pieces, language, cut, owner=owner, keep=keep, phone=phone)
    async for piece in _before_the_answer(sentences, cut, keep) if phone and language in SCRIPT_LANGUAGES else sentences:
        out = held + piece
        stop = _ENDED.search(out)
        held = out[stop.start():] if stop else ""
        if stop:
            out = out[: stop.start()]
        if out:
            yield out
    if held:
        yield held


async def _before_the_answer(sentences: AsyncIterator[str], cut: Callable[[], None], keep: str) -> AsyncIterator[str]:
    """`_spoken` gives an English sentence whole and an Indian one from its first letters on. The first plain English sentence, and what comes behind it, waits for the first Indian letter: then the plain English ones are left out.
    None comes: the reply is English to its end, and is spoken unchanged. Whatever follows the first Indian letter flows as before."""
    waiting: list[str] = []
    answered = False
    async for piece in sentences:
        if not answered and _INDIAN.search(piece):
            answered = True
            for sentence in waiting:
                if not plain_english(sentence.replace(keep, "") if keep else sentence):
                    yield sentence
                    continue
                cut()
                if keep and keep in sentence:
                    yield keep
            waiting = []
        if answered or not (waiting or plain_english(piece)):
            yield piece
        else:
            waiting.append(piece)
    for sentence in waiting:
        yield sentence


async def _spoken(pieces: AsyncIterator[str], language: str, cut: Callable[[], None], *, owner: bool = False, keep: str = "", phone: bool = False) -> AsyncIterator[str]:
    """The model's text without its own notes, sentence by sentence; `cut` is told once for each. A sentence flows from its first Indian letter on; an English one is held to its end (in an English call: for its first
    HOLD_CHARS). `keep`: a mark that stays also when its sentence goes."""
    buf, passing, dropping, cuts = "", False, False, 0
    gone = ""   # the last letters of a flowing sentence that went out: its full stop may be among them

    def look(sentence: str) -> str:
        nonlocal cuts
        if passing:
            return sentence
        if dropping or is_thought(sentence, language, owner=owner, phone=phone):
            cuts += 1
            cut()
            return keep if keep and keep in sentence else ""
        if cuts and not re.search(r"[^\W_]", sentence):
            return ""   # (the dots between two notes)
        return sentence

    async for piece in pieces:
        if passing and piece[:1].isspace() and _ENDED.search(gone) and not _SHORT_FORM.search(gone):
            passing = False   # the sentence ended with what is out already: this is the next one
        buf += piece
        while (end := _first_end(buf)) is not None:
            out = look(buf[:end])
            buf, passing, dropping = buf[end:], False, False
            if out:
                yield out
        if not buf or dropping:
            continue
        if not passing:
            indian = _INDIAN.search(buf)
            if indian is not None:
                before = buf[: indian.start()].replace("\u2019", "'")   # "The caller asked రేపు సెలవా, so I reply ...": a note that quotes them
                dropping = (_SURE_OWNER if owner else _SURE).search(before) is not None and len(before.split()) >= 3
                passing = not dropping
            elif language == "en" and len(buf) > HOLD_CHARS:
                passing = not is_thought(buf, language, owner=owner, phone=phone) and not (phone and _ENGLISH_CALL_BEGUN.search(buf))
        if passing:
            yield buf
            gone, buf = (gone + buf)[-12:], ""
    if buf:
        out = look(buf)
        if out:
            yield out


class WithoutThoughts:
    """Talk now (the owner and their team): the same filter around the fast model. Nothing left: asked once more, then "say that again?"."""

    def __init__(self, inner: StreamingLlm, language: Callable[[], str]) -> None:
        self._inner, self._language = inner, language
        self.thoughts_cut = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        from app.telephony import apology

        language, cuts, wrote = self._language(), 0, False

        def cut() -> None:
            nonlocal cuts
            cuts += 1
            self.thoughts_cut += 1

        for attempt in range(2):
            try:
                async for piece in only_spoken(self._inner.stream(system, messages, model), language, cut, owner=True):
                    if wrote or piece.strip():
                        wrote = True
                        yield piece
            except Exception:   # noqa: BLE001 - the second try only: the line below is said instead of nothing
                if attempt == 0 or wrote:
                    raise
            if wrote or not cuts:
                break
        if cuts:
            log.info("own_thoughts talk cut=%d said=%s", cuts, wrote)   # (counts only)
            if not wrote:
                yield apology.lines_of(language)[0]
