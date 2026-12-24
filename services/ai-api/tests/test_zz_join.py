"""Joint behaviour: clock times, prices, language."""
# ruff: noqa
from __future__ import annotations
import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any
import pytest
from app.conversation.chunker import ClauseBuffer
from app.talk_training.guard import SAFE, GuardedTts
from app.telephony import fact_pack as fp, hours_guard, shop_hours

OPEN = {"open": "10:30", "close": "20:30"}
WEEK: dict[str, Any] = {d: OPEN for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
NOW = datetime(2026, 12, 24, 11, 20, tzinfo=fp.IST)
NAMES = frozenset({"kanchi saree", "కంచి చీర", "silk saree", "कांची साड़ी", "ಕಂಚಿ ಸೀರೆ"})
class Voice:
    sample_rate = 24000
    def __init__(self) -> None: self.said: list[str] = []
    async def _n(self) -> AsyncIterator[bytes]:
        yield b"\0\0"
    def stream(self, text: str, language: str, *a: Any, **k: Any) -> Any:
        self.said.append(text); return self._n()
def make(caller: str, week: Any = WEEK) -> tuple[Voice, GuardedTts]:
    v = Voice(); hours: Any = shop_hours.of({"hours": {"weekly": week, "closed_dates": []}, "notes": "", "faqs": []})
    pack = fp.FactPack((), frozenset({1500000}), 0, names=NAMES, own_numbers=frozenset(), shop_hours=hours)
    g = GuardedTts(v, [], allowed_paise=pack.allowed_paise); g.hours_guard = hours_guard.Guard(hours, lambda: NOW); g.knows(pack); g.note_caller(caller)
    return v, g
def say(caller: str, line: str, language: str, week: Any = WEEK) -> str:
    v, g = make(caller, week); buf = ClauseBuffer(hold=g.holds_piece); pieces = []
    for i in range(0, len(line), 3): pieces += buf.feed(line[i:i+3])
    for p in [*pieces, *buf.flush()]: g.stream(p, language)
    return " ".join(v.said)
ASK = {"te": "కంచి చీర ఎంత? ఎప్పటి వరకు తెరిచి ఉంటుంది?", "en": "how much is the kanchi saree?", "hi": "कांची साड़ी कितने की है?", "kn": "ಕಂಚಿ ಸೀರೆ ಎಷ್ಟು?"}
GOOD = {"te": "కంచి చీర 15,000 రూపాయలు, షాపు ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటుంది.", "en": "The kanchi saree is 15,000 rupees, and we are open from 10:30 in the morning to 8:30 in the evening.",
        "hi": "कांची साड़ी 15,000 रुपए की है, और दुकान सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुली है।", "kn": "ಕಂಚಿ ಸೀರೆ 15,000 ರೂಪಾಯಿ, ಅಂಗಡಿ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತದೆ."}
@pytest.mark.parametrize("lang", ["te", "en", "hi", "kn"])
@pytest.mark.parametrize("asked", ["price", "none"])
def test_good_price_and_good_time(lang: str, asked: str) -> None:
    said = say(ASK[lang] if asked == "price" else "", GOOD[lang], lang)   # (te: asks the price and the hours)
    assert SAFE[lang] not in said and "15,000" in said and (lang == "te" or said == GOOD[lang]), said
def test_hours_nobody_asked_for_after_a_price_question() -> None:
    assert SAFE["te"] not in say("కంచి చీర ఎంత?", GOOD["te"], "te")
@pytest.mark.parametrize("lang", ["te", "en", "hi", "kn"])
@pytest.mark.parametrize("rupee", [True, False])
def test_wrong_price_and_good_time(lang: str, rupee: bool) -> None:
    line = GOOD[lang].replace("15,000", "14,000")
    if not rupee:
        for w in (" రూపాయలు", " rupees", " रुपए", " ರೂಪಾಯಿ"): line = line.replace(w, "")
    said = say(ASK[lang] if lang != "te" else "కంచి చీర ఎంత?", line, lang)
    assert "14,000" not in said, said
@pytest.mark.parametrize("lang", ["te", "en", "hi", "kn"])
def test_good_price_and_wrong_time(lang: str) -> None:
    line = {"te": GOOD["te"].replace("పదిన్నర", "పది గంటల"), "en": GOOD["en"].replace("10:30", "10"), "hi": GOOD["hi"].replace("साढ़े दस", "दस"), "kn": GOOD["kn"].replace("ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ", "ಹತ್ತು ಗಂಟೆಯಿಂದ")}[lang]
    said = say(ASK[lang], line, lang); print(said)
    assert "15,000" in said and SAFE[lang] not in said and line != said, said
def test_every_ready_time_passes_the_money_check() -> None:
    bad = []
    from app.telephony import clock_words
    for lang in ("te", "en", "hi", "kn"):
        for a in range(6 * 60, 13 * 60, 15):
            for b in range(17 * 60, 23 * 60, 45):
                week = {d: {"open": f"{a//60:02}:{a%60:02}", "close": f"{b//60:02}:{b%60:02}"} for d in ("mon","tue","wed","thu","fri","sat","sun")}
                line = clock_words.span(a, b, lang) + {"te": " తెరిచి ఉంటాం అండీ.", "en": " we are open.", "hi": " खुला रहता है।", "kn": " ತೆರೆದಿರುತ್ತೆ ರೀ."}[lang]
                name = {"te": "కంచి చీర ", "en": "Silk saree ", "hi": "कांची साड़ी ", "kn": "ಕಂಚಿ ಸೀರೆ "}[lang]
                for caller in ("", "silk saree timings?", "how much is it and when are you open?"):
                    v, g = make(caller, week); g.hours_guard = None; g.stream(name + line, lang)
                    if v.said != [name + line]: bad.append((lang, caller, line, v.said))
    print(len(bad), bad[:6]); assert not bad

def test_a_time_one_turn_after_a_price_question_is_no_amount() -> None:
    for lang, first, second, line in (("en", "how much is the kanchi saree?", "can I come tomorrow?", "Yes, please come at half past ten."), ("te", "కంచి చీర ఎంత?", "రేపు రావచ్చా?", "రేపు ఉదయం పదిన్నరకి రండి."),
                                      ("hi", "कांची साड़ी कितने की है?", "क्या मैं कल आऊँ?", "कल सुबह साढ़े दस बजे आइए।"), ("kn", "ಕಂಚಿ ಸೀರೆ ಎಷ್ಟು?", "ನಾಳೆ ಬರಬಹುದಾ?", "ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಗೆ ಬನ್ನಿ.")):
        v, g = make(first); g.note_caller(second); g.stream(line, lang)
        assert v.said and g.amounts_blocked == 0, (lang, v.said)
def test_a_bare_wrong_price_one_turn_after_the_question_is_still_blocked() -> None:
    v, g = make("how much is the kanchi saree?"); g.note_caller("the maroon one"); g.stream("That is 14,000.", "en")
    assert "14,000" not in " ".join(v.said) and g.amounts_blocked == 1

@pytest.mark.parametrize("lang", ["te", "en", "hi", "kn"])
def test_a_festival_nobody_saved_gets_the_same_line_every_time_it_is_asked_for(lang: str) -> None:
    """The opening-hours guard asks for the "who finds out" line more than once in a reply: "one safe line per reply" must not make the second one empty."""
    v, g = make({"te": "ఉగాదికి షాపు తెరిచి ఉంటుందా?", "en": "Are you open on Ugadi?", "hi": "क्या उगादि को दुकान खुली रहेगी?", "kn": "ಯುಗಾದಿಗೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?"}[lang])
    first = g.ready_answer(lang)
    assert first and g.ready_answer(lang) == first
    g.stream(first, lang)
    g.stream({"te": "అవును, ఉగాదికి తెరిచి ఉంటాం.", "en": "Yes, we are open on Ugadi.", "hi": "हाँ, उगादि पर खुला है।", "kn": "ಹೌದು, ಯುಗಾದಿಗೆ ತೆರೆದಿರುತ್ತೆ."}[lang], lang)
    assert v.said == [first], v.said
def test_a_time_on_a_goal_call_is_no_amount() -> None:
    v = Voice(); g = GuardedTts(v, [], goal_tone="friendly", allowed_paise=frozenset({1500000})); g.note_caller("when shall I come?")
    g.stream("Please come at half past ten in the morning.", "en"); assert v.said and "half past ten" in v.said[0], v.said
