"""From written text to what an engine is given (job pronunciation-quality): normalise (numbers, money, dates, times, units, abbreviations, links, emoji) -> the lexicon (script of the voice's language, a workspace's
own words, phoneme forms) -> for an ENGLISH voice only, the older English respellings of app/conversation/pronounce.py ("Kannada" -> "Kun-nuh-dah"). The caller's string is never changed in place; captions and the chat keep the
written text."""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Iterable

from app.agents.register.address import CALL_TITLES_TE
from app.conversation.pronounce import Pronunciations, default_pronunciations
from app.pronunciation.brand import speak_brand
from app.pronunciation.lexicon import Lexicon, OwnerWord, shared
from app.pronunciation.normalise import normalise
from app.text_spacing import space_scripts

# 1 Dec 2026 (the owner): on a Telugu call the days of the week are said in English ("Monday to Saturday", "Saturday పదకొండుకి"), whatever the model wrote; the written caption keeps what was written
_DAYS_EN = {"సోమవారం": "Monday", "మంగళవారం": "Tuesday", "బుధవారం": "Wednesday", "గురువారం": "Thursday", "శుక్రవారం": "Friday", "శనివారం": "Saturday", "ఆదివారం": "Sunday"}
_TELUGU_DAYS = re.compile(r"(?<![\u0C00-\u0C7F])(" + "|".join(_DAYS_EN) + r")(?![\u0C00-\u0C7F])")
# 1 Dec 2026 (the owner heard a gap inside "hello andi"): a greeting or a yes and its అండీ / సార్ / మేడం are one phrase; a comma or dots written between them are not spoken as a pause
_GREETING_AND_ANDI = re.compile(r"(?<![\u0C00-\u0C7F])(హలో|హా|అవును|సరే|నమస్కారం|సారీ|ఓకే|[Oo]kay)\s*(?:,|…|\.{2,})\s*(?=(?:అండీ|అండి|" + "|".join(CALL_TITLES_TE) + r")(?![\u0C00-\u0C7F]))")

class SpeechText:
    def __init__(self, legacy: Pronunciations | None = None, lexicon: Lexicon | None = None) -> None:
        self._legacy = legacy or default_pronunciations()
        self._lexicon = lexicon or shared()

    def with_owner_words(self, words: Iterable[OwnerWord]) -> SpeechText:
        return SpeechText(self._legacy, self._lexicon.with_owner_words(words))

    @property
    def lexicon(self) -> Lexicon:
        return self._lexicon

    def prepare(self, text: str, language: str, engine: str | None = None) -> str:
        """The text for `engine` (cartesia | sarvam_v4 | None) in a voice of `language`."""
        out = normalise(speak_brand(space_scripts(text)), language)   # the brand first: "Stack19" is never read as a number (owner, 6 Nov 2026)
        out = self._lexicon.apply(out, language, engine)
        if language == "te":
            out = _GREETING_AND_ANDI.sub(r"\1 ", out)
            out = _TELUGU_DAYS.sub(lambda m: _DAYS_EN[m.group(1)], out)
        return self._legacy.apply(out, language, engine) if language == "en" else out
