"""The filters of a reply one after the other: the model's own notes first (phone_llm.py), then hours, prices and stock (talk_training/guard.py). A reply that one filter emptied gets one line in its place, never two."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from app.conversation import own_thoughts
from app.conversation.chunker import ClauseBuffer
from app.talk_training.follow_up import FollowUp
from app.talk_training.guard import GuardedTts
from app.telephony import fact_pack, hours_guard, shop_hours
from app.telephony.phone_llm import PhoneLlm
from app.telephony.stock_words import without_stock

NOTES = "Caller is asking in Hindi, so I reply in Hindi. Also I should keep it short."
DAY = {"open": "10:30", "close": "20:30"}
WEEK: dict[str, Any] = {d: DAY for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
ASKED = [("te", "రేపు ఎన్ని గంటలకు తెరుస్తారు?"), ("te", "పండగ రోజు షాప్ ఉంటుందా?"), ("te", "కంచి చీర ధర ఎంత?"), ("te", "ఆ చీర స్టాక్ ఉందా?"),
         ("hi", "सोमवार सुबह कितने बजे खुलती है?"), ("hi", "त्योहार के दिन दुकान खुली रहती है?"), ("hi", "कांची साड़ी कितने की है?"),
         ("kn", "ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ ಎಷ್ಟು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೀರಾ?"), ("kn", "ಹಬ್ಬದ ದಿನ ಅಂಗಡಿ ಇರುತ್ತಾ?"), ("kn", "ಕಂಚಿ ಸೀರೆ ಎಷ್ಟು?"),
         ("en", "What time do you open on Monday morning?"), ("en", "Are you open on festival days?"), ("en", "How much is the kanchi saree?"), ("en", "Is it in stock?")]


class _Model:
    def __init__(self, reply: str) -> None:
        self.reply, self.asked = reply, 0

    async def stream(self, *_: Any, **__: Any) -> AsyncIterator[str]:
        self.asked += 1
        for i in range(0, len(self.reply), 4):
            yield self.reply[i:i + 4]


class _Voice:
    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, *_: Any, **__: Any) -> Any:
        self.said.append(text)
        return iter(())


def _call(language: str, asked: str, reply: str, who: FollowUp | None = None) -> tuple[int, str]:
    hours: Any = shop_hours.of({"hours": {"weekly": WEEK, "closed_dates": []}, "notes": "", "faqs": []})
    voice, model = _Voice(), _Model(reply)
    tts = GuardedTts(voice, [], allowed_paise=frozenset({1500000}))
    tts.hours_guard = hours_guard.Guard(hours, lambda: datetime(2026, 12, 24, 12, 0, tzinfo=fact_pack.IST))
    tts.follow_up = who
    tts.note_caller(asked)
    llm: Any = PhoneLlm(model, "Shop", lambda: language)
    llm.follow_up = who
    llm.code_says = tts.code_says
    buffer = ClauseBuffer(tts.holds_piece)

    async def go() -> None:
        ours = tts.ready_answer(language)
        async for piece in llm.stream("S", [{"role": "user", "content": asked}], "m"):
            if ours:
                buffer.already_started()
                tts.stream(ours, language)
                ours = ""
            for part in buffer.feed(piece):
                tts.stream(part, language)
        for part in buffer.flush():
            tts.stream(part, language)

    asyncio.run(go())
    return model.asked, " ".join(voice.said)


@pytest.mark.parametrize("who", [None, FollowUp("owner")])
@pytest.mark.parametrize(("language", "asked"), ASKED)
def test_only_notes_twice_gives_one_line(language: str, asked: str, who: FollowUp | None) -> None:
    times, said = _call(language, asked, NOTES, who)
    assert times == 2 and said and "Caller" not in said
    finds_out = sum(said.count(w) for w in ("అడిగి", "కనుక్కుని", "पूछकर", "ಕೇಳಿ", "get back to you"))
    assert finds_out <= 1


def test_notes_then_an_unlisted_price_gives_one_line() -> None:
    times, said = _call("en", "How much is the kanchi saree?", NOTES + " It is 9,999 rupees. It costs 9,999 rupees.", FollowUp("owner"))
    assert times == 1 and "9,999" not in said and said.count("get back to you") == 1


def test_notes_then_only_a_stock_claim() -> None:
    assert _call("en", "Is it in stock?", NOTES + " It is in stock.") == (1, "We have it.")


def test_the_gate_replies_change_only_where_they_should() -> None:
    """All gate C and D replies: the notes filter changes two, the stock filter three others."""
    raw = json.loads((Path(__file__).parent / "fixtures" / "gate_c_replies.json").read_text(encoding="utf-8"))
    assert sum(own_thoughts.has_thoughts(text, language) for language, text in raw["gate_c"]) == 2
    assert sorted(language for language, text in raw["gate_c"] if without_stock(text, language) != text) == ["en", "en", "hi"]
    for language in ("te", "hi", "kn", "en"):   # (gate D: whatever the call's language was)
        assert not [text for text in raw["gate_d"] if without_stock(text, language) != text]
