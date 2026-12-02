"""Respectful reactions on a call (2 Dec 2026: the owner's mother heard a bare "ఆ" between the replies and found it rude and lazy; she is an older person and Cartesia draws a lone "ఆ" out into "aaa").

A reaction at the start of a reply is a full, respectful word with the polite word (అవునండీ, సరేనండీ, అలాగేనండీ); "ఓహో అండీ" at most once in a call; never a bare ఆ, ఆఁ, ఊ, హ్మ్, హా, ఆహా or ఓహో in front of the sentence. This is the post-filter in the speak guard (the prompt asks for the same, the filter holds it whatever the model wrote).
Only a bare interjection followed by a mark (ఆ, ... / ఆహా! / హా. / ఓహో…), or ఓహో / ఆహా in front of a word that is not అండీ, is taken out, and the sentence is kept: "ఆ details ఈ call లో ..." (ఆ = that) is a word and stays.
A business that chose the casual tone keeps its reactions (the filter is off there). No customer word is logged: a count only."""

# ruff: noqa: E501
from __future__ import annotations

import re
from dataclasses import dataclass, field

_BARE = r"(?:ఆహా|ఓహో|ఓహ్|అహా|ఆఁ|ఆ|ఊఁ|ఊ|హ్మ్|హమ్|హా)"
_MARK = r"(?:\.\.\.|…|[,.!?])"
_LEAD_MARKED = re.compile(rf"^\s*{_BARE}\s*{_MARK}+\s*")                       # "ఆ, విన్నాం అండీ." / "ఓహో! సరే" / "హా."
_LEAD_OOHO_ANDI = re.compile(r"^\s*(?:ఓహో|ఆహా|అహా)\s+అండీ\s*[,.!…]*\s*")           # the one respectful use: "ఓహో అండీ, ..."
_LEAD_OOHO_WORD = re.compile(r"^\s*(?:ఓహో|ఆహా|అహా|ఓహ్)\s+(?=\S)")                 # "ఓహో bank లో" (a reaction with no polite word)


@dataclass
class Reactions:
    """One per call: remembers whether the one "ఓహో అండీ" has been said."""

    enabled: bool = True
    ooho_used: bool = False
    stripped: int = 0
    _log: list[str] = field(default_factory=list)

    def filter(self, text: str, language: str) -> str:
        """The piece without a bare interjection in front of it (Telugu only). Empty when nothing else was there."""
        if not self.enabled or language != "te" or not text:
            return text
        out = text
        for _ in range(2):   # "ఆ, ఓహో, ..." (two in a row)
            before = out
            if _LEAD_OOHO_ANDI.match(out):
                if not self.ooho_used:
                    self.ooho_used = True
                    break
                out = _LEAD_OOHO_ANDI.sub("", out, count=1)
            elif _LEAD_MARKED.match(out):
                out = _LEAD_MARKED.sub("", out, count=1)
            elif _LEAD_OOHO_WORD.match(out):
                out = _LEAD_OOHO_WORD.sub("", out, count=1)
            if out == before:
                break
            self.stripped += 1
        return out.strip()
