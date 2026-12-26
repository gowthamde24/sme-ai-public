"""The last net (24 Dec 2026): each filter's own cut sentence is the WHOLE reply, sent through the real path of a call (the model's filters, the pieces, the voice guard, the pipeline). The caller always hears something, and one line, not two."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

import pytest

from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
from app.conversation.parts import Session
from app.conversation.pipeline import Conversation
from app.talk_training.follow_up import FollowUp
from app.talk_training.guard import GuardedTts
from app.telephony import apology, fact_pack, hours_guard, shop_hours
from app.telephony.phone_llm import PhoneLlm

DAY = {"open": "10:30", "close": "20:30"}
WEEK: dict[str, Any] = {d: DAY for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
HOURS: Any = shop_hours.of({"hours": {"weekly": WEEK, "closed_dates": []}, "notes": "", "faqs": []})
LANGUAGES = ("te", "hi", "kn", "en")
VISIT = {"te": "రేపు సాయంత్రం ఏడు తర్వాత రావచ్చా?", "hi": "कल शाम सात बजे के बाद आ सकते हैं?", "kn": "ನಾಳೆ ಸಂಜೆ ಏಳು ಗಂಟೆ ನಂತರ ಬರಬಹುದಾ?", "en": "Can I come after 7 pm tomorrow?"}
OTHER = {"te": "నీలం రంగు చీర కావాలి", "hi": "मुझे नीली साड़ी चाहिए", "kn": "ನನಗೆ ನೀಲಿ ಸೀರೆ ಬೇಕು", "en": "I want a blue saree"}
REPLIES: dict[str, dict[str, str]] = {
    "notes": dict.fromkeys(LANGUAGES, "Caller is asking about the saree, so I reply politely. Also I should keep it short."),
    "stock": {"te": "స్టాక్ ఉంది అండీ.", "hi": "स्टॉक में है जी।", "kn": "ಸ್ಟಾಕ್ ಇದೆ ರೀ.", "en": "It is in stock."},
    "hard after seven": {"te": "ఏడు గంటల తర్వాత కష్టం అండీ.", "hi": "जी, सात बजे के बाद मुश्किल है जी।", "kn": "ಏಳು ಗಂಟೆ ನಂತರ ಕಷ್ಟ ರೀ.", "en": "After 7 pm it may be difficult."},
    "wrong hours": {"te": "ఉదయం ఏడు గంటలకు తెరుస్తాం అండీ.", "hi": "सुबह सात बजे खुलता है जी।", "kn": "ಬೆಳಿಗ್ಗೆ ಏಳು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೆ ರೀ.", "en": "We open at seven in the morning."},
    "price twice": {"te": "ధర 9,999 రూపాయలు అండీ. అది 9,999 రూపాయలు.", "hi": "दाम 9,999 रुपये है। वह 9,999 रुपये की है।", "kn": "ಬೆಲೆ 9,999 ರೂಪಾಯಿ. ಅದು 9,999 ರೂಪಾಯಿ.", "en": "It is 9,999 rupees. It costs 9,999 rupees."},
    "never say": dict.fromkeys(LANGUAGES, "Guaranteed lifetime colour."),
    "sound only": {"te": "ఓహో.", "hi": "ओहो।", "kn": "ಓಹೋ.", "en": "Oho."},
    "goodbye": {"te": "సరే అండీ, thank you, bye! [END]", "hi": "ठीक है जी, धन्यवाद, bye! [END]", "kn": "ಸರಿ ರೀ, ಧನ್ಯವಾದ, bye! [END]", "en": "Okay, thank you, bye! [END]"},
    "end mark": dict.fromkeys(LANGUAGES, "[END]"),
    "language": {"te": "ఇప్పుడు తెలుగులో మాట్లాడతాను అండీ.", "hi": "अब मैं हिंदी में बात करूँगी।", "kn": "ಈಗ ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡ್ತೀನಿ ರೀ.", "en": "I will speak in English now."},
}
OTHERS = {"te": "ఇప్పుడు హిందీలో మాట్లాడతాను.", "hi": "अब मैं तेलुगु में बात करूँगी।", "kn": "ಈಗ ತೆಲುಗಿನಲ್ಲಿ ಮಾತಾಡ್ತೀನಿ.", "en": "I will speak in Telugu now."}
REPLIES["another language"] = OTHERS
WHO = ("అడిగి", "కనుక్కుని", "पूछकर", "ಕೇಳಿ", "get back to you")


def call(language: str, caller: str, reply: str, *, goal: bool = False, times: int = 1, size: int = 5) -> list[str]:
    """What the voice says in the last of `times` turns with the same reply; the history keeps the same."""
    said: list[str] = []

    async def go() -> None:
        voice: Any = FakeTts()
        inner = voice.stream

        def stream(text: str, *a: Any, **k: Any) -> Any:
            said.append(text)
            return inner(text, *a, **k)

        voice.stream = stream
        tts = GuardedTts(voice, ["guaranteed"], goal_tone="friendly" if goal else None, allowed_paise=frozenset({150000}))
        tts.follow_up = FollowUp("owner")
        if not goal:
            tts.hours_guard = hours_guard.Guard(HOURS, lambda: datetime(2026, 12, 24, 12, 0, tzinfo=fact_pack.IST))
        llm: Any = PhoneLlm(FakeLlm(tuple(reply[i:i + size] for i in range(0, len(reply), size))), "Shop", lambda: language)
        llm.follow_up, llm.goal_call = tts.follow_up, goal
        llm.code_says, llm.asks_again = tts.code_says, tts.asks_again
        conv = Conversation(stt=FakeStt(text=caller), llm=llm, tts=tts, playout=FakePlayout(), session=Session(system="s", language=language), models={"fast": "f", "strong": "s"})
        for _ in range(times):
            said.clear()
            tts.note_caller(caller)
            await conv.run_turn(FakeAudioSource())
        kept = [m["content"] for m in conv.session.history if m["role"] == "assistant"]
        assert not said or kept and kept[-1], "the history keeps what was said"

    asyncio.run(go())
    return said


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("asked", ["visit", "other"])
@pytest.mark.parametrize("filter_name", list(REPLIES))
def test_a_reply_that_a_filter_empties_gets_one_line(filter_name: str, asked: str, language: str) -> None:
    for goal in (False, True):
        said = call(language, (VISIT if asked == "visit" else OTHER)[language], REPLIES[filter_name][language], goal=goal)
        text = " ".join(said)
        assert text.strip(), (filter_name, goal)
        assert sum(text.count(w) for w in WHO) <= 1 and len(said) == len(set(said)), said
        assert text.count(apology.lines_of(language)[0]) <= 1


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_question_a_goal_call_asks_again_is_not_answered_with_silence(language: str) -> None:
    question = {"te": "మీరు ఏ రోజు వస్తారు?", "hi": "आप किस दिन आएँगे?", "kn": "ನೀವು ಯಾವ ದಿನ ಬರ್ತೀರಾ?", "en": "Which day will you come?"}[language]
    assert call(language, OTHER[language], question, goal=True, times=2) == [apology.lines_of(language)[0]]
    assert call(language, OTHER[language], question, goal=True) == [question]


def test_a_good_reply_gets_no_line_behind_it() -> None:
    assert call("en", OTHER["en"], "Yes, we have it in green.") == ["We have it in green."]   # (no "yes" to a statement: openers.py, 26 Dec 2026)


def test_before_anybody_has_spoken_there_is_no_line() -> None:
    assert GuardedTts(FakeTts(), []).instead_of_silence("en") == ""


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_question_about_a_visit_gets_the_hours_not_the_owner(language: str) -> None:
    said = " ".join(call(language, VISIT[language], REPLIES["hard after seven"][language]))
    assert any(w in said for w in ("ఎనిమిదిన్నర", "साढ़े आठ", "ಎಂಟೂವರೆ", "8:30")) and not any(w in said for w in WHO), said
    said = " ".join(call(language, VISIT[language], REPLIES["never say"][language]))
    assert said.strip()


@pytest.mark.parametrize("size", [1, 4, 8, 400])
@pytest.mark.parametrize(("language", "reply"), [
    ("en", "Sorry, after 7 pm it is not possible, our tailor leaves at six."), ("en", "After 7 pm it is not possible, the tailor leaves at six."), ("en", "It may be difficult after 7 pm, our tailor leaves early."),
    ("hi", "सात बजे के बाद मुश्किल है जी, टेलर छह बजे चले जाते हैं।"), ("te", "ఏడు గంటల తర్వాత కష్టం అండీ, టైలర్ ఆరు గంటలకు వెళ్ళిపోతారు."), ("kn", "ಏಳು ಗಂಟೆ ನಂತರ ಕಷ್ಟ ರೀ, ಟೈಲರ್ ಆರು ಗಂಟೆಗೆ ಹೋಗ್ತಾರೆ."),
])
def test_a_real_reason_stays_whole_on_a_call(language: str, reply: str, size: int) -> None:
    """The first piece ended at the comma, and the reason behind it came too late (review, 24 Dec 2026)."""
    assert " ".join(call(language, VISIT[language], reply, size=size)) == reply
