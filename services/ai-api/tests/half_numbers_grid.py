"""The sentences of test_half_numbers_as_live.py: half numbers x endings x verbs x item x what was asked, in four languages. The fixture tests/fixtures/half_numbers_live.json holds what the live code of 24 Dec 2026 (main b4a5f61e)
did with each: "1" spoken as it is, "0" blocked. To write it again, run this file inside that commit's services/ai-api: python <path>/half_numbers_grid.py <out.json>."""
# ruff: noqa: E501
from __future__ import annotations

import json
import sys
from collections.abc import AsyncIterator, Iterator
from typing import Any, NamedTuple

from app.talk_training.guard import GuardedTts
from app.telephony.fact_pack import FactPack

ITEM = {"te": "కంచి చీర ", "hi": "कांची साड़ी ", "kn": "ಕಂಚಿ ಸೀರೆ ", "en": "The kanchi saree: "}
PART = {"te": "రాత్రి ", "hi": "शाम ", "kn": "ಸಂಜೆ ", "en": ""}
PRICE = {"te": "ధర ఎంత?", "hi": "दाम कितना है?", "kn": "ಬೆಲೆ ಎಷ್ಟು?", "en": "How much is it?"}
SMALL = {"te": "మెరూన్ ది", "hi": "लाल वाली", "kn": "ಕೆಂಪು", "en": "the maroon one"}
HALVES = {"te": ("ఒకటిన్నర", "పదిన్నర", "పద్నాలుగున్నర"), "hi": ("डेढ़", "ढाई", "साढ़े दस"), "kn": ("ಎರಡೂವರೆ", "ಹತ್ತೂವರೆ", "ಹದಿನಾಲ್ಕೂವರೆ"), "en": ("two and a half", "ten and a half", "half past ten")}
ENDINGS = {
    "te": {"": "", "at": "కి", "until": " వరకు", "after": " తర్వాత", "from": " నుంచి", "clock": " గంటలకి"},
    "hi": {"": "", "at": " में", "until": " तक", "after": " के बाद", "from": " से", "clock": " बजे"},
    "kn": {"": "", "at": "ಗೆ", "until": "ವರೆಗೆ", "after": " ಮೇಲೆ", "from": "ಯಿಂದ", "clock": " ಗಂಟೆಗೆ"},
    "en": {"": "", "at": "at ", "until": "until ", "after": "after ", "from": "from ", "part": " in the evening"},
}
VERBS = {
    "te": {"": " అండీ", "come": " రండి", "come here": " మా షాపుకి రండి", "stay": " ఉంటాం", "open": " తెరిచి ఉంటాం", "give": " ఇస్తాం", "start": " మొదలు", "get": " దొరుకుతుంది", "buy": " తీసుకోండి", "comes to": " వస్తుంది",
           "give come": " ఇస్తాం రండి", "give, come": " ఇస్తాం, షాపుకి రండి", "start come": " మొదలు రండి", "word come": " పట్టు రండి", "half, come": " అండీ, రండి", "half, open": " అండీ, షాపు తెరిచి ఉంది"},
    "hi": {"": " जी", "come": " आइए", "come here": " हमारी दुकान पर आइए", "stay": " हम यहाँ रहेंगे", "open": " खुला है", "give": " दे देंगे", "start": " शुरू है", "get": " मिलेगी", "buy": " ले लीजिए", "comes to": " आ जाएगी",
           "give come": " दे देंगे आइए", "give, come": " दे देंगे, दुकान पर आइए", "start come": " शुरू है आइए", "word come": " रेशम आइए", "half, come": " जी, आइए", "half, open": " जी, दुकान खुली है"},
    "kn": {"": " ರೀ", "come": " ಬನ್ನಿ", "come here": " ನಮ್ಮ ಅಂಗಡಿಗೆ ಬನ್ನಿ", "stay": " ಇರ್ತೀವಿ", "open": " ತೆರೆದಿರುತ್ತೆ", "give": " ಕೊಡ್ತೀವಿ", "start": " ಶುರು", "get": " ಸಿಗುತ್ತೆ", "buy": " ತಗೊಳ್ಳಿ", "comes to": " ಬರುತ್ತೆ",
           "give come": " ಕೊಡ್ತೀವಿ ಬನ್ನಿ", "give, come": " ಕೊಡ್ತೀವಿ, ಅಂಗಡಿಗೆ ಬನ್ನಿ", "start come": " ಶುರು ಬನ್ನಿ", "word come": " ರೇಷ್ಮೆ ಬನ್ನಿ", "half, come": " ರೀ, ಬನ್ನಿ", "half, open": " ರೀ, ಅಂಗಡಿ ತೆರೆದಿದೆ"},
    "en": {"": "It is ", "come": "Please come ", "come here": "Come to our shop ", "stay": "We are here ", "open": "We are open ", "give": "We give it ", "start": "It starts ", "get": "You get it ", "buy": "Take it ", "comes to": "It comes ",
           "give come": "Come, we give it ", "give, come": "Visit us, we give it ", "start come": "Come, it starts "},
}


class Case(NamedTuple):
    language: str
    half: str
    part: bool
    ending: str
    verb: str
    item: bool
    asked: str   # "now", "before" (one turn earlier) or "never"
    text: str


def grid() -> Iterator[Case]:
    for language in ("te", "hi", "kn", "en"):
        for half in HALVES[language]:
            for part in (False, True) if PART[language] else (False,):
                for ending, end in ENDINGS[language].items():
                    for verb, words in VERBS[language].items():
                        for item in (False, True):
                            middle = f"{words}{end}{half}" if language == "en" and ending != "part" else f"{words}{half}{end}" if language == "en" else f"{PART[language] if part else ''}{half}{end}{words}"
                            for asked in ("now", "before", "never"):
                                yield Case(language, half, part or ending == "part", ending, verb, item, asked, f"{ITEM[language] if item else ''}{middle}.")


class Voice:
    sample_rate = 24000

    def __init__(self) -> None:
        self.said: list[str] = []

    async def _none(self) -> AsyncIterator[bytes]:
        yield b"\0\0"

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> AsyncIterator[bytes]:
        self.said.append(text)
        return self._none()


def spoken(case: Case) -> bool:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({1500000}))
    if hasattr(tts, "knows"):
        tts.knows(FactPack((), frozenset({1500000}), 0, names=frozenset({"kanchi saree", "కంచి చీర", "कांची साड़ी", "ಕಂಚಿ ಸೀರೆ"}), own_numbers=frozenset()))
    for caller in {"now": [PRICE], "before": [PRICE, SMALL], "never": [{x: "hello" for x in PRICE}]}[case.asked]:
        tts.note_caller(caller[case.language])
    tts.stream(case.text, case.language)
    return voice.said == [case.text]


if __name__ == "__main__":
    out: dict[str, str] = {}
    for c in grid():
        out[c.language] = out.get(c.language, "") + str(int(spoken(c)))
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
