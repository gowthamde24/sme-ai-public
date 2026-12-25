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
# in a Telugu, Hindi or Kannada call the next sentence may stand right behind the stop: "(7 pm).जी", "अच्छा।Free slots", "polite \"जी\".Yes", "the answer.Yes"
_END_GLUED = re.compile(r"[.?!\u0964\u2026]+[\"')\]\u201d\u2019]*(?=[\s\u0900-\u0963\u0966-\u0d7f])|(?:(?<=[\u0900-\u0963\u0966-\u0d7f\"')\]\u201d])|(?<=[a-z]{3}))[.?!\u0964\u2026]+(?=[A-Z\[(])|\n")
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
_FAREWELL = re.compile(r"^\W*(?:(?:okay|ok|sure|alright|yes|hello|hi|namaste)\W+)?(?:thank|thanks|have an?\s+(?:good|nice|great|lovely|wonderful)|good\s+(?:morning|afternoon|evening|night|day)|see you)\b", re.IGNORECASE)
# the same notes in an English phone call: these two only ("it isn't in my facts" alone may be said to a customer)
_ENGLISH_CALL = re.compile(r"\bso,?\s+i\s+should\s+say\s+(?:i'll|that)\b(?!.*\?)|^\W*(?:so,?\s+|also,?\s+)?keep\s+(?:it\s+)?to\s+(?:\w+\s+){0,2}short\s+sentences?\b", re.IGNORECASE)
_ENGLISH_CALL_BEGUN = re.compile(r"\bso?,?$|\bso,?\s+(?:i(?:\s+(?:s\w*(?:\s+(?:s\w*(?:\s+\S*)?)?)?)?)?)?$", re.IGNORECASE)   # "so I should say I'l": held a few letters longer than HOLD_CHARS


def plain_english(sentence: str) -> bool:
    """A whole sentence in Latin letters only that SAYS something in English (not a name, an item, a price, opening days, a thank-you)."""
    if any(ch.isalpha() and not ch.isascii() for ch in sentence) or _FAREWELL.search(sentence):
        return False
    words = [w.split("'")[0].lower() for w in re.findall(r"[A-Za-z][A-Za-z']*", _CLOCK_AND_MONTH.sub(" ", sentence.replace("\u2019", "'")))]
    return len(words) >= MIN_WORDS and sum(w in _LITTLE for w in words) >= 2 and any(w in _SAYING for w in words)


# (25 Dec 2026, final6, jhi-10: "[Hindi call. free slots offered only for Friday 25 Dec 17:00/19:00 ... आज सुबह ...", "Hindi reply in Devanagari. Free slots: Fri 17:00, Fri 19:00 today. ... (7 pm).जी, आज ...") Notes in
# telegram style have no pronoun and no verb, so the rule above took them for names. In such a call the SCRIPT decides: no sentence of the answer is long and wholly in Latin letters (none in about 800 real replies)
LONG = 5         # words of a sentence that is no name, price, opening days, address or thank-you
LONG_START = 8   # words of English in front of the first Indian letter of the same sentence (the longest real one, a list of sarees: 5)
_LATIN = re.compile(r"[A-Za-z][A-Za-z']*")
_QUOTE = tuple("\"'(\u201c\u2018")
_BRACKET = re.compile(r"^\s*[\[{]")
_MARKED = re.compile(r"(?i:\b" + _LANGUAGE + r"\s+(?:call|caller|reply|response|script|speaker)\b|\b(?:devanagari|(?:telugu|kannada)\s+(?:script|letters))\b)")
_FOR_THE_EYE = re.compile(r"\b(?:1[3-9]|2[0-3]):[0-5]\d\b|\d:\d\d\s*/\s*\d|\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b[\s,.]*\d")   # "17:00", "10:30/12:00", "Fri 25 Dec": how our list of free times writes them
_DAYS = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_A_FACT = re.compile(r"@|\bwww\.|\d{8,}|(?:\brs\.?|\u20b9)\s*\d|\d\s*rupees\b|\b" + _DAYS + r"\s+to\s+" + _DAYS + r"\b|\b(?:near|next to|opposite)\b", re.IGNORECASE)
_TO_A_CALLER = re.compile(r"\b(?:i|we|us|our|you|your|please|sorry)\b", re.IGNORECASE)
_OPENER = re.compile(r"^\W*(?:okay|ok|yes|no|sure|hello|hi|namaste|alright|right|great|good|fine|sorry|welcome)\b", re.IGNORECASE)


def _a_name(sentence: str) -> bool:
    return all(w[:1].isupper() or w in ("and", "of", "the") for w in _LATIN.findall(sentence))


def _about_the_reply(sentence: str) -> bool:
    return (_BRACKET.search(sentence) or _ENGLISH_CALL.search(sentence.replace("\u2019", "'"))) is not None or (_MARKED.search(sentence) is not None and _TO_A_CALLER.search(sentence) is None)


def _a_sure_note(sentence: str) -> bool:
    return _about_the_reply(sentence) or (_FOR_THE_EYE.search(sentence) is not None and _TO_A_CALLER.search(sentence) is None)


def _for_the_caller(sentence: str) -> bool:
    return any(rx.search(sentence) for rx in (_FAREWELL, _OPENER, _TO_A_CALLER, _A_FACT))


def _without_the_plan(waiting: list[str], quoted: bool) -> list[str]:
    """A reply that is English to its end ("Offer only 10:30, 17:00. Begin with the answer. Yes, you can come."): was there a sure note, it begins behind the last one, at the first sentence that speaks to the caller. No such sentence:
    nothing is left when the note is about the reply itself (the model is then asked once more, never silence); else it stays whole."""
    at = max((i for i, sentence in enumerate(waiting) if not sentence or _a_sure_note(sentence)), default=-1)
    if at < 0:
        return waiting
    rest = next((waiting[i:] for i in range(at + 1, len(waiting)) if _for_the_caller(waiting[i])), None)
    if rest is None and not (quoted or any(_about_the_reply(sentence) for sentence in waiting)):
        return waiting
    return rest or []


def in_the_wrong_script(sentence: str, *, answered: bool) -> bool:
    """A sentence without one Indian letter that is no part of a Telugu, Hindi or Kannada answer. `answered`: words of the answer went before it; then what speaks to the caller stays."""
    if any(ch.isalpha() and not ch.isascii() for ch in sentence):
        return False
    if _a_sure_note(sentence):
        return True
    if _FAREWELL.search(sentence) or (answered and (_TO_A_CALLER.search(sentence) or _A_FACT.search(sentence))):
        return False
    return plain_english(sentence) or (len(_LATIN.findall(sentence)) >= LONG and not _A_FACT.search(sentence) and not _a_name(sentence))


def _start_of_notes(before: str) -> bool:
    """The English in front of the first Indian letter of a sentence: notes without a stop ("Hindi reply, offer five or seven today जी, ..."), not "Saturday ఉదయం", "Gadwal, Kanchi pattu సారీస్"."""
    return _BRACKET.search(before) is not None or _MARKED.search(before) is not None or (len(_LATIN.findall(before)) >= LONG_START and not _A_FACT.search(before))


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


def _first_end(text: str, end: re.Pattern[str] = _END) -> int | None:
    """Where the first sentence ends; a colon ends one only while it is all English ("The caller asks in Telugu: రేపు ...")."""
    ends = [m.end() for m in end.finditer(text) if not _SHORT_FORM.search(text[: m.end()])][:1]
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
    async for piece in _before_the_answer(sentences, cut, keep) if phone and language in SCRIPT_LANGUAGES else (text async for text, _ in sentences):
        out = held + piece
        stop = _ENDED.search(out)
        held = out[stop.start():] if stop else ""
        if stop:
            out = out[: stop.start()]
        if out:
            yield out
    if held:
        yield held


async def _before_the_answer(sentences: AsyncIterator[tuple[str, bool]], cut: Callable[[], None], keep: str) -> AsyncIterator[str]:
    """`_spoken` gives an English sentence whole and an Indian one from its first letters on. In front of the answer an English sentence waits for the first Indian letter (a plain "Okay." or "Thank you." does not). Was one of them a
    note, all that waited goes; else all is spoken. None comes: the reply is English to its end, and is spoken unchanged but for a sure plan in front (`_without_the_plan`). Behind the first Indian letter a note goes too, with the English that follows it up to the next Indian
    letter; the rest flows as before."""
    waiting: list[str] = []
    answered = noted = False
    blank = ""   # what stood between the sentences around a note

    def bare(sentence: str) -> str:
        return sentence.replace(keep, "") if keep else sentence

    def left_out(gone: list[str]) -> str:
        for sentence in gone:
            if re.search(r"[^\W_]", bare(sentence)):
                cut()
        return keep if keep and any(keep in sentence for sentence in gone) else ""

    async for piece, inside in sentences:   # `inside`: a sentence that has begun in Indian letters goes on: its English words are its own
        if _INDIAN.search(piece):
            if not answered:
                noted = any(not sentence or in_the_wrong_script(bare(sentence), answered=False) for sentence in waiting)
            out = left_out(waiting) if noted else "".join(waiting)
            if answered and noted and not piece[:1].isspace():
                blank = " "
            answered, noted, waiting = True, False, []
            yield out + blank + piece
            blank = ""
        elif inside:
            yield piece
        elif not answered:
            if piece and not waiting and (_FAREWELL.search(piece) or (_OPENER.search(piece) and len(_LATIN.findall(piece)) < MIN_WORDS)) and not _a_sure_note(piece):
                yield piece
            else:
                waiting.append(piece)
        elif not piece or noted or in_the_wrong_script(bare(piece), answered=True):
            noted = True
            mark = left_out([*waiting, piece])
            waiting = []
            if mark:
                yield mark
        elif not _for_the_caller(piece):
            waiting.append(piece)   # "Free slots:" goes or stays with what comes next
        else:
            for sentence in waiting:
                yield sentence
            waiting = []
            yield piece
    if not answered:
        rest = _without_the_plan([bare(sentence) for sentence in waiting], "" in waiting)
        if len(rest) < len(waiting):
            mark = left_out(waiting[: len(waiting) - len(rest)])
            waiting = [mark, *waiting[len(waiting) - len(rest):]]
    for sentence in waiting:
        yield sentence


async def _spoken(pieces: AsyncIterator[str], language: str, cut: Callable[[], None], *, owner: bool = False, keep: str = "", phone: bool = False) -> AsyncIterator[tuple[str, bool]]:
    """The model's text without its own notes, sentence by sentence; `cut` is told once for each. A sentence flows from its first Indian letter on; an English one is held to its end (in an English call: for its first
    HOLD_CHARS). `keep`: a mark that stays also when its sentence goes. Each piece comes with whether it goes on with a sentence that is flowing already; "" stands
    where a note that quotes an Indian word ("Reply in Hindi, polite \"जी\".") was left out."""
    buf, passing, dropping, quoted, cuts = "", False, False, False, 0
    script = phone and language in SCRIPT_LANGUAGES
    ends = _END_GLUED if script else _END
    gone = ""   # the last letters of a flowing sentence that went out: its full stop may be among them

    def quoting(before: str) -> bool:
        return script and before[-1:] in _QUOTE and _start_of_notes(before)

    def without_a_start(text: str) -> str:
        nonlocal cuts
        first = _INDIAN.search(text) if script else None
        if first is None or not _start_of_notes(text[: first.start()].replace(keep, "") if keep else text[: first.start()]):
            return text
        cuts += 1
        cut()
        return (" " if text[:1].isspace() else "") + (keep if keep and keep in text[: first.start()] else "") + text[first.start():]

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
        return without_a_start(sentence)

    async for piece in pieces:
        if passing and (piece[:1].isspace() or (script and _END_GLUED.search(gone + piece[:1], max(len(gone) - 4, 0)) is not None)) and _ENDED.search(gone) and not _SHORT_FORM.search(gone):
            passing = False   # the sentence ended with what is out already: this is the next one
        buf += piece
        while (end := _first_end(buf, ends)) is not None:
            indian = None if passing or dropping else _INDIAN.search(buf[:end])
            quoted = quoted or (indian is not None and quoting(buf[: indian.start()]))
            dropping = dropping or quoted
            out, inside = look(buf[:end]), passing
            buf, passing, dropping = buf[end:], False, False
            if out or quoted:
                yield out, inside
            quoted = False
        if not buf or dropping:
            continue
        inside_already = passing
        if not passing:
            indian = _INDIAN.search(buf)
            if indian is not None:
                before = buf[: indian.start()].replace("\u2019", "'")   # "The caller asked రేపు సెలవా, so I reply ...": a note that quotes them
                dropping = (_SURE_OWNER if owner else _SURE).search(before) is not None and len(before.split()) >= 3
                quoted = not dropping and quoting(before)
                dropping = dropping or quoted
                passing = not dropping
            elif language == "en" and len(buf) > HOLD_CHARS:
                passing = not is_thought(buf, language, owner=owner, phone=phone) and not (phone and _ENGLISH_CALL_BEGUN.search(buf))
        if passing:
            if not inside_already:
                buf = without_a_start(buf)
            yield buf, inside_already
            gone, buf = (gone + buf)[-12:], ""
    if buf:
        out = look(buf)
        if out or quoted:
            yield out, passing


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
