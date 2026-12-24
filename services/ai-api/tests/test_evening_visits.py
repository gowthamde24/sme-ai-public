"""A simulated call of 24 Dec 2026: "can I come tomorrow EVENING?" was answered with "noon or one o'clock?", and after "okay" and a misheard goodbye with the same question again. The model had only the day's earliest free times.
Now the free times are spread over each day, a wish outside the list is noted, and which time to come is asked at most twice before the call lets it go. All words are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony import hours_guard, persona, shop_hours, visit_question
from app.telephony.inbound_store import InboundStore
from app.telephony.shop_hours import IST
from tests.test_okay_is_an_answer import BYE, LANGS, OKAY, PRICE, Talk

COMES = {"te": "రేపు సాయంత్రం రావచ్చా?", "hi": "क्या मैं कल शाम को आ सकती हूँ?", "kn": "ನಾಳೆ ಸಂಜೆ ಬರಬಹುದಾ?", "en": "Can I come tomorrow evening?"}
ASKS = {
    "te": ("Visit కోసం పన్నెండు గంటలు, ఒంటి గంట మధ్య ఏ time బాగుంటుంది?", "మీకు ఏ టైమ్ వీలవుతుంది?", "పన్నెండు గంటలకి వస్తారా, ఒంటి గంటకి వస్తారా?"),
    "hi": ("विज़िट के लिए बारह बजे या एक बजे, कौन सा समय ठीक रहेगा?", "आप किस समय आना चाहेंगे?", "बारह बजे आएंगे या एक बजे?"),
    "kn": ("ವಿಸಿಟ್‌ಗೆ ಹನ್ನೆರಡು ಗಂಟೆ, ಒಂದು ಗಂಟೆ, ಯಾವ ಸಮಯ ಸರಿ ಹೋಗುತ್ತೆ?", "ನೀವು ಯಾವ ಸಮಯಕ್ಕೆ ಬರ್ತೀರಾ?", "ಹನ್ನೆರಡು ಗಂಟೆಗೆ ಬರ್ತೀರಾ, ಒಂದು ಗಂಟೆಗೆ ಬರ್ತೀರಾ?"),
    "en": ("For the visit, does 12 or 1 o'clock suit you?", "What time will you come?", "Would you like to come at 12 or at 1?"),
}
NEWS = {"te": "పట్టు చీరలు ఉన్నాయి అండీ.", "hi": "सिल्क की साड़ियाँ हैं जी।", "kn": "ರೇಷ್ಮೆ ಸೀರೆಗಳು ಇವೆ ರೀ.", "en": "We have silk sarees."}
MISHEARD = {"te": "ఆ", "hi": "हम्म", "kn": "ಹಾಂ", "en": "hmm"}
EVENING = {"te": "సాయంత్రం అయితే మంచిది", "hi": "शाम को", "kn": "ಸಂಜೆ", "en": "In the evening"}
OTHER = {"te": "మా టీమ్ ఏ టైమ్‌కి కాల్ చేస్తే బాగుంటుంది?", "hi": "टीम किस समय कॉल करे तो ठीक रहेगा?", "kn": "ನಮ್ಮ ಟೀಮ್ ಯಾವ ಸಮಯಕ್ಕೆ ಕಾಲ್ ಮಾಡಿದ್ರೆ ಸರಿ?", "en": "What time suits you for the team's call?"}
LET_GO = visit_question.LET_GO


def asked_twice(language: str) -> Talk:
    talk = Talk(language)
    first, second, _ = ASKS[language]
    assert talk.says(COMES[language], first) == first
    assert talk.says(OKAY[language], second) == second, "the second time is still asked"
    return talk


@pytest.mark.parametrize("language", LANGS)
def test_a_third_visit_question_lets_it_go(language: str) -> None:
    for third in ASKS[language]:
        for caller in (OKAY[language], MISHEARD[language]):
            assert asked_twice(language).says(caller, third) == LET_GO[language]
    talk = asked_twice(language)
    assert talk.says(MISHEARD[language], f"{NEWS[language]} {ASKS[language][0]}") == f"{NEWS[language]} {LET_GO[language]}", "the answer before it is kept"
    assert talk.events == [], "nothing hangs up"


@pytest.mark.parametrize("language", LANGS)
def test_our_own_repair_after_okay_does_not_ask_a_third_time(language: str) -> None:
    talk = asked_twice(language)
    said = talk.says(OKAY[language], BYE[language])   # the model closes: before, our last question came once more, the third in the call
    assert said == persona.ANYTHING_ELSE[language] and talk.events == ["invited"]


@pytest.mark.parametrize("language", LANGS)
def test_who_names_a_time_or_a_visit_is_asked_as_before(language: str) -> None:
    for caller in (EVENING[language], COMES[language]):
        assert asked_twice(language).says(caller, ASKS[language][2]) == ASKS[language][2]


@pytest.mark.parametrize("language", LANGS)
def test_only_the_time_of_a_visit_counts(language: str) -> None:
    talk = asked_twice(language)
    for reply in (PRICE[language], OTHER[language], NEWS[language]):
        assert talk.says(MISHEARD[language], reply) == reply
    assert not visit_question.asks(OTHER[language]) and all(map(visit_question.asks, ASKS[language]))


@pytest.mark.parametrize("language", LANGS)
def test_the_voice_says_the_line_that_lets_go(language: str) -> None:
    said: list[str] = []

    class Voice:
        sample_rate = 24000

        def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
            said.append(text)

            async def none() -> Any:
                yield b"\0\0"
            return none()

    week = {day: {"open": "10:30", "close": "20:30"} for day in shop_hours.KEYS} | {"sun": None}
    tts = GuardedTts(Voice(), [], allowed_paise=frozenset())
    hours = shop_hours.of({"hours": {"weekly": week, "closed_dates": []}})
    assert hours is not None
    tts.hours_guard = hours_guard.Guard(hours, lambda: datetime(2026, 12, 26, 11, 0, tzinfo=IST))
    for caller in (OKAY[language], COMES[language]):   # (tomorrow is a Sunday: closed)
        tts.note_caller(caller)
        tts.stream(LET_GO[language], language)
    assert said[0] == LET_GO[language]


def test_the_instructions_answer_first_and_keep_a_wish_outside_the_list() -> None:
    text = persona.system_prompt(business="X", assistant=None, language="te", purpose="inbound", facts=[], customer_first_name=None, visit_slots=("Fri 25 Dec 10:30", "Fri 25 Dec 19:00"))
    assert "FIRST answer what they asked" in text and "the part of the day they named" in text and "note it as their wish" in text and "at most twice" in text
    assert "offer ONLY these free times" in text and "Never offer or agree to any other time" in text


def test_the_call_reads_times_for_every_part_of_three_days(monkeypatch: Any) -> None:
    asked: list[tuple[str, dict[str, Any]]] = []
    store = object.__new__(InboundStore)

    def call(name: str, args: dict[str, Any]) -> list[dict[str, str]]:
        asked.append((name, args))
        return [{"date": "2026-12-25", "start": "19:00"}]

    monkeypatch.setattr(store, "_call", call)
    tenant = uuid.uuid4()
    assert store.visit_slots(tenant) == [{"date": "2026-12-25", "start": "19:00"}]
    assert asked == [("visit_slots_for_call", {"p_tenant_id": str(tenant), "p_limit": 12})]


def test_pieces_come_out_a_sentence_at_a_time() -> None:
    async def pieces() -> Any:
        for piece in ("We have silk ", "sarees. What time ", "will you come? ", "Is it for a wedding?"):
            yield piece

    async def go() -> list[str]:
        return [p async for p in visit_question.let_go(pieces(), "LINE.")]

    assert asyncio.run(go()) == ["We have silk sarees. ", "LINE. ", "Is it for a wedding?"]
