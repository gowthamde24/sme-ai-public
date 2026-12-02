"""Respectful reactions on a call (2 Dec 2026: the owner's mother heard a bare "ఆ" between the replies and found it rude and lazy; she is an older person and Cartesia draws a lone "ఆ" out into "aaa").

A reaction at the start of a reply is a full, respectful word with the polite word (అవునండీ, సరేనండీ, అలాగేనండీ); "ఓహో అండీ" at most once in a call; never a bare ఆ, ఆఁ, ఊ, హ్మ్, హా, ఆహా or ఓహో in front of the sentence. This is the post-filter in the speak guard (the prompt asks for the same, the filter holds it whatever the model wrote).
What is taken out, at the start of a piece and at the start of a later sentence or clause ("సరే అండీ, ఆ, చెప్పండి" -> "సరే అండీ, చెప్పండి"), and the sentence is kept:
  * a bare interjection (also ఆఆ, ఆ ఆ, ఊఊ, ఊహూ, ఓ, హా హా, హాఁ, హ్మ్మ్, మ్మ్, ఆహ్, ఆహాహా, ఔనా, a joiner after the letter) followed by a mark (, . ! ? ; : । — – - … ... and the full-width ，、), with quotes, brackets or stars around it;
  * the same followed by a SPACE and a word of a closed list of acknowledgements (సరే, అవును, అవునండీ, అలాగే, చెప్పండి, రండి, ఉన్నాయ్, okay, ok): "ఆ చెప్పండి" -> "చెప్పండి";
  * ఓహో / ఆహా / అహా / ఓహ్ in front of any other word ("ఓహో bank లో");
  * an interjection that is the whole piece ("ఆ", "హా హా!").
What stays: a word that only looks like one ("ఆ details ఈ call లో ..." with ఆ = that, ఆహారం, ఆమె, హాయ్, హాల్, ఊరు, అవునండీ), the OTT service ("ఆహా app లో చూడండి", "ఆహా OTT", "ఆహా Sarees": ఆహా in front of a Latin-script word or యాప్ / ఓటీటీ), an initial in front of a name ("ఆ. రాము గారు వచ్చారు"), "ఓహ్ మై గాడ్".
A business that chose the casual tone keeps its reactions (the filter is off there). No customer word is logged: a count only."""

# ruff: noqa: E501
from __future__ import annotations

import re
from dataclasses import dataclass, field

_TELUGU = "ఀ-౿"
_JOIN = "‌‍"
# one bare interjection (the longer forms first); it must end at a word edge, so ఆమె, ఆహారం, హాయ్, హాల్, ఊరు are never matched
_ONE = r"(?:ఆహాహా|ఆహా|ఆహ్|ఓహో|ఓహ్|అహా|ఆఆ+|ఆఁ|ఆ|ఊఊ+|ఊహూ|ఊఁ|ఊ|ఓ|హ్మ్(?:మ్)+|హ్మ్|హమ్|హాఁ|హా|మ్(?:మ్)+|ఔనా)"
_TOKEN = rf"(?:{_ONE}[{_JOIN}]*(?![{_TELUGU}]))"
_SEQ = rf"{_TOKEN}(?:\s+{_TOKEN})*"
_OPEN = r"[\"“‘(\[*_«「『【]*"
_CLOSE = r"[\"”’)\]*_»」』】]*"
_HEAD = re.compile(rf"(?P<open>{_OPEN})(?P<seq>{_SEQ})(?P<close>{_CLOSE})")
_MARK = r"(?:\.\.\.|…|[,.!?;:।—–，、]|(?<=\s)-+|-+(?=\s))"
_MARKS = re.compile(rf"\s*(?:{_MARK}\s*)+(?:{_CLOSE})\s*")
_ACK = re.compile(r"\s+(?=(?:సరే|అవును|అవునండీ|అలాగే|చెప్పండి|చెప్పండీ|రండి|రండీ|ఉన్నాయ్)|(?i:okay|ok)(?![A-Za-z]))")
_OOHO_WORDS = {"ఆహా", "అహా", "ఓహో", "ఓహ్"}
_AHA = {"ఆహా", "అహా"}
_LEAD_OOHO_ANDI = re.compile(r"^\s*(?:ఓహో|ఆహా|అహా)\s+అండీ\s*[,.!…]*\s*")           # the one respectful use: "ఓహో అండీ, ..."
_ANDI_NEXT = re.compile(r"\s+అండీ")
_OMG = re.compile(r"\s+మై\s+గాడ్")                                                 # "ఓహ్ మై గాడ్"
_LATIN_NEXT = re.compile(r"\s+[A-Za-z]")                                          # "ఆహా app లో", "ఆహా OTT", "ఆహా Sarees": the OTT service
_BRAND_NEXT = re.compile(rf"\s+(?:యాప్|ఓటీటీ|ఒటీటీ)(?![{_TELUGU}])")
_INITIALS = {"ఆ", "ఊ", "ఓ"}
_NAME_NEXT = re.compile(r"\s*\S+\s+(?:గారు|గారి|గారిని|గారితో|గారికి|సార్|మేడం)")      # "ఆ. రాము గారు వచ్చారు": an initial and a name
_SENTENCE_START = re.compile(r"[,.!?…।;:”\")\]’]\s+")
_PAIRS = {"(": ")", "[": "]", "“": "”", "‘": "’", "«": "»", "「": "」", "『": "』", "【": "】"}


def _closing_quotes(text: str, opened: str) -> str:
    """The quote or bracket that was opened in front of a removed interjection loses its closing mate, so no stray one is left at the end."""
    for ch in opened:
        closer = _PAIRS.get(ch, ch)   # " * _ close themselves
        if closer == ch:
            if text.count(ch) % 2 == 1:
                i = text.rfind(ch)
                text = text[:i] + text[i + 1 :]
        elif text.count(closer) > text.count(ch):
            i = text.rfind(closer)
            text = text[:i] + text[i + 1 :]
    return text


def _head(text: str, p: int, *, at_start: bool) -> tuple[int, str] | None:
    """If a bare interjection to take out stands at position `p`: (where the rest of the sentence begins, the quotes opened in front of it)."""
    m = _HEAD.match(text, p)
    if m is None:
        return None
    seq, end, opened = m.group("seq"), m.end(), m.group("open")
    rest = text[end:]
    marks = _MARKS.match(rest)
    if marks is not None:
        if marks.group(0).strip() == "." and seq in _INITIALS and _NAME_NEXT.match(rest, marks.end()):
            return None   # "ఆ. రాము గారు ..." is an initial and a name
        return end + marks.end(), opened
    if not rest.strip():
        return len(text), opened   # the whole piece
    ack = _ACK.match(rest)
    if ack is not None:
        return end + ack.end(), opened
    if seq in _OOHO_WORDS and rest[:1].isspace():
        if _OMG.match(rest) or (seq in _AHA and (_LATIN_NEXT.match(rest) or _BRAND_NEXT.match(rest))):
            return None
        if not at_start and _ANDI_NEXT.match(rest):
            return None
        return end + len(rest) - len(rest.lstrip()), opened
    return None


@dataclass
class Reactions:
    """One per call: remembers whether the one "ఓహో అండీ" has been said."""

    enabled: bool = True
    ooho_used: bool = False
    stripped: int = 0
    _log: list[str] = field(default_factory=list)

    def filter(self, text: str, language: str) -> str:
        """The piece without a bare interjection in front of it or in front of a later sentence (Telugu only). Empty when nothing else was there."""
        if not self.enabled or language != "te" or not text:
            return text
        out = text
        head_kept = False   # the one "ఓహో అండీ" of the call stays where it stands
        for _ in range(12):   # "ఆ, ఓహో, ..." (several in a row), and one per sentence
            first = len(out) - len(out.lstrip())
            if not head_kept and _LEAD_OOHO_ANDI.match(out):
                if not self.ooho_used:
                    self.ooho_used = True
                    head_kept = True
                else:
                    out = _LEAD_OOHO_ANDI.sub("", out, count=1)
                    self.stripped += 1
                    continue
            starts = ([first] if not head_kept else []) + [m.end() for m in _SENTENCE_START.finditer(out)]
            for p in starts:
                found = _head(out, p, at_start=(p == first))
                if found is None:
                    continue
                end, opened = found
                out = _closing_quotes(out[:p] + out[end:], opened) if opened else out[:p] + out[end:]
                self.stripped += 1
                break
            else:
                break
        return out.strip()
